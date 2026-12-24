"""Insert or remove the single November payment used for the quarantine demo."""

import argparse
import json
import subprocess
import time

from dataset import COMPOSE, DATA, data_lock, run_sql


PAYMENT = {
    "realty_id": 1,
    "user_id": 1,
    "price": 12345,
    "invoice_deadline": "2023-12-09",
    "created_at": "2023-12-05 13:15:00",
}
MATCH = " AND ".join(f"{key} = '{value}'" for key, value in PAYMENT.items())


def copies():
    return int(run_sql(f"""
        SELECT count() FROM clusterAllReplicas('energosbyt', energosbyt.fact_payments)
        WHERE {MATCH}
    """))


def send_orphan():
    if copies():
        return
    shard = (PAYMENT["realty_id"] - 1) % 3 + 1
    subprocess.run(
        COMPOSE + ["exec", "-T", "energosbyt_kafka", "kafka-console-producer",
                   "--bootstrap-server", "localhost:9092", "--topic", f"payments_shard{shard}"],
        input=json.dumps(PAYMENT) + "\n", text=True, timeout=30, check=True,
    )


def remove_orphan():
    run_sql(f"""
        ALTER TABLE fact_payments ON CLUSTER energosbyt
        DELETE WHERE {MATCH} SETTINGS mutations_sync = 2
    """)


def set_demo_payment(present: bool):
    with data_lock(DATA):
        if present:
            send_orphan()
            expected = 2
        else:
            remove_orphan()
            expected = 0

        deadline = time.monotonic() + 60
        while copies() != expected:
            if time.monotonic() >= deadline:
                raise RuntimeError("The demo payment did not converge on both replicas")
            time.sleep(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["demo-orphan", "demo-fix"])
    args = parser.parse_args()
    set_demo_payment(args.command == "demo-orphan")
    print("Clear the November 2023 DAG run to refresh the mart and quarantine.")
