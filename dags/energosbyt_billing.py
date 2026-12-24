import logging
from datetime import date, datetime, timedelta

from airflow.exceptions import AirflowException
from airflow.sdk import dag, get_current_context, task

from billing import MOSCOW, billing_month, repository


log = logging.getLogger(__name__)


@dag(
    dag_id="energosbyt_billing",
    schedule="0 3 11 * *",
    start_date=datetime(2023, 11, 1, tzinfo=MOSCOW),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=15)},
)
def energosbyt_billing():
    @task
    def refresh_billing_month() -> str:
        month = billing_month(get_current_context()["data_interval_start"])
        repository.refresh(month)
        return month.isoformat()

    @task(multiple_outputs=False)
    def validate_billing(month: str) -> dict:
        stats = repository.validate(date.fromisoformat(month))
        if (
            stats["rows"] != stats["invoices"]
            or stats["rows"] != stats["objects"]
            or stats["total_charged"] != stats["invoiced"]
            or stats["missing_addresses"]
            or stats["invalid_debts"]
        ):
            raise AirflowException(f"Invalid billing month {month}: {stats}")
        return {
            "month": month,
            "charged": stats["total_charged"],
            "paid": stats["total_paid"],
            "orphans": stats["orphans"],
        }

    @task.branch
    def pick_path(totals: dict) -> str:
        selected = "quarantine" if totals["orphans"] else "publish"
        get_current_context()["ti"].xcom_push(key="selected_branch", value=selected)
        return selected

    @task(multiple_outputs=False)
    def quarantine() -> dict:
        totals = get_current_context()["ti"].xcom_pull(task_ids="validate_billing")
        repository.refresh_quarantine(date.fromisoformat(totals["month"]), totals["orphans"])
        return totals

    @task(multiple_outputs=False)
    def publish() -> dict:
        totals = get_current_context()["ti"].xcom_pull(task_ids="validate_billing")
        repository.refresh_quarantine(date.fromisoformat(totals["month"]), 0)
        log.info("Витрина месяца %s опубликована", totals["month"])
        return totals

    @task(trigger_rule="none_failed_min_one_success")
    def summary():
        ti = get_current_context()["ti"]
        # Clear can leave the skipped branch's XCom from the preceding attempt.
        selected = ti.xcom_pull(task_ids="pick_path", key="selected_branch")
        totals = ti.xcom_pull(task_ids=selected)
        if not totals:
            raise AirflowException(f"Missing billing summary from {selected}")
        log.info(
            "Месяц %(month)s, начислено %(charged)d коп., собрано %(paid)d коп., платежей-сирот %(orphans)d",
            totals,
        )

    totals = validate_billing(refresh_billing_month())
    branch = pick_path(totals)
    published = publish()
    quarantined = quarantine()
    branch >> [published, quarantined] >> summary()


energosbyt_billing()
