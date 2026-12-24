from datetime import date
from pathlib import Path

import clickhouse_connect
from airflow.sdk import BaseHook


SQL_DIR = Path(__file__).parent
WRITE_SETTINGS = {"distributed_foreground_insert": 1, "insert_quorum": 2, "insert_deduplicate": 0}


def connect():
    connection = BaseHook.get_connection("energosbyt_ch")
    return clickhouse_connect.get_client(
        host=connection.host,
        port=connection.port,
        username=connection.login,
        password=connection.password,
        database=connection.schema,
    )


def drop_month(client, table: str, month: date):
    partition = month.year * 100 + month.month
    client.command(
        f"ALTER TABLE {table} ON CLUSTER energosbyt DROP PARTITION {partition}",
        settings={"alter_sync": 2},
    )


def refresh(month: date):
    sql = (SQL_DIR / "refresh.sql").read_text()
    with connect() as client:
        drop_month(client, "mart_billing", month)
        client.command(sql, parameters={"month": month}, settings=WRITE_SETTINGS)


def validate(month: date) -> dict:
    sql = (SQL_DIR / "validate.sql").read_text()
    orphans = (SQL_DIR / "orphans.sql").read_text()
    with connect() as client:
        totals = client.query(sql, parameters={"month": month}).first_item
        totals["orphans"] = client.query(
            f"SELECT count() FROM ({orphans})", parameters={"month": month}
        ).first_row[0]
    return totals


def refresh_quarantine(month: date, orphan_count: int):
    with connect() as client:
        drop_month(client, "bad_payments", month)
        if orphan_count:
            orphans = (SQL_DIR / "orphans.sql").read_text()
            client.command(
                f"INSERT INTO bad_payments_dist SELECT *, now() FROM ({orphans})",
                parameters={"month": month},
                settings=WRITE_SETTINGS,
            )
