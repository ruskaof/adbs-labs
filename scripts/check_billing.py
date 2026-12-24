"""Exercise manual Airflow runs, Clear and Kafka quarantine on the lab fixtures."""

import time
from urllib.parse import quote, urlencode

from airflow_api import DAG_PATH, wait_for_airflow
from dataset import run_sql
from demo_payment import MATCH, copies, set_demo_payment


RUNS = f"{DAG_PATH}/dagRuns"


def run_month(api, logical_date, orphans=0):
    timestamp = f"{logical_date}T00:00:00+03:00"
    query = urlencode({"logical_date_gte": timestamp, "logical_date_lte": timestamp})
    runs = api.request(f"{RUNS}?{query}")["dag_runs"]
    if runs:
        path = f"{RUNS}/{quote(runs[0]['dag_run_id'], safe='')}"
        api.request(f"{path}/clear", "POST", {"dry_run": False})
    else:
        run = api.request(RUNS, "POST", {"logical_date": timestamp})
        path = f"{RUNS}/{quote(run['dag_run_id'], safe='')}"

    deadline = time.monotonic() + 180
    while api.request(path)["state"] not in ("failed", "success"):
        if time.monotonic() >= deadline:
            raise TimeoutError(path)
        time.sleep(2)

    tasks = api.request(f"{path}/taskInstances")["task_instances"]
    states = {task["task_id"]: task["state"] for task in tasks}
    assert states == {
        "refresh_billing_month": "success",
        "validate_billing": "success",
        "pick_path": "success",
        "summary": "success",
        "publish": "skipped" if orphans else "success",
        "quarantine": "success" if orphans else "skipped",
    }, states
    attempt = next(task["try_number"] for task in tasks if task["task_id"] == "summary")
    logs = api.request(f"{path}/taskInstances/summary/logs/{attempt}")["content"]
    assert any(f"платежей-сирот {orphans}" in line.get("event", "") for line in logs), path
    print(logical_date, states, flush=True)


def snapshot():
    return run_sql("""
        SELECT billing_month, count(), groupBitXor(cityHash64(*)) FROM mart_billing_dist
        WHERE billing_month BETWEEN '2023-11-01' AND '2024-01-01'
        GROUP BY billing_month ORDER BY billing_month
    """)


def check_amounts():
    differences = run_sql("""
        SELECT m.billing_month, m.realty_id, m.charged, i.price, m.paid, sum(p.price)
        FROM mart_billing_dist AS m
        GLOBAL LEFT JOIN fact_invoice_dist AS i
            ON i.realty_id = m.realty_id AND i.deadline = addDays(addMonths(m.billing_month, 1), 9)
        GLOBAL LEFT JOIN fact_payments_dist AS p
            ON p.realty_id = i.realty_id AND p.invoice_deadline = i.deadline
        WHERE m.billing_month BETWEEN '2023-11-01' AND '2024-01-01'
        GROUP BY m.billing_month, m.realty_id, m.charged, m.paid, i.realty_id, i.price
        HAVING i.realty_id = 0 OR m.charged != i.price OR m.paid != sum(p.price)
        LIMIT 1
    """)
    assert not differences, f"Billing mismatch (month, object, charged, invoice, paid, payments): {differences}"


def check_billing(api):
    november = "2023-12-15"
    for logical_date in (november, "2024-01-15", "2024-02-15"):
        run_month(api, logical_date)
    check_amounts()
    baseline = snapshot()
    assert [row.split()[:2] for row in baseline.splitlines()] == [
        ["2023-11-01", "1000"], ["2023-12-01", "1000"], ["2024-01-01", "1000"]
    ], baseline
    run_month(api, november)
    assert snapshot() == baseline
    quarantined = f"SELECT count() FROM bad_payments_dist WHERE {MATCH}"
    try:
        set_demo_payment(True)
        for _ in range(2):
            run_month(api, november, orphans=1)
            assert run_sql(quarantined) == "1"
            assert snapshot() == baseline
    finally:
        set_demo_payment(False)
    run_month(api, november)
    assert run_sql(quarantined) == "0"
    assert snapshot() == baseline


if __name__ == "__main__":
    if copies():
        raise SystemExit("Run make demo-fix before the integration check")
    airflow = wait_for_airflow()
    paused = airflow.request(DAG_PATH)["is_paused"]
    if paused:
        airflow.request(DAG_PATH, "PATCH", {"is_paused": False})
    try:
        check_billing(airflow)
    finally:
        if paused:
            airflow.request(DAG_PATH, "PATCH", {"is_paused": True})
