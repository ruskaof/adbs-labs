"""Publish the lab period in calendar order, batching records for all six topics."""

import json
import os
import signal
from collections import defaultdict
from datetime import date, timedelta
from urllib.request import Request, urlopen

from confluent_kafka import Producer

from dataset import DAYS, START, daily_usage


def rows(query):
    endpoint = f"http://{os.environ['CLICKHOUSE_HOST']}:{os.environ['CLICKHOUSE_HTTP_PORT']}/"
    headers = {"X-ClickHouse-User": os.environ["CLICKHOUSE_USER"],
               "X-ClickHouse-Key": os.environ["CLICKHOUSE_PASSWORD"],
               "X-ClickHouse-Database": os.environ["CLICKHOUSE_DATABASE"]}
    with urlopen(Request(endpoint, (query + " FORMAT JSONEachRow").encode(), headers), timeout=30) as result:
        return [json.loads(row) for row in result]


def payments(invoice, sequence):
    bucket = (int(invoice["realty_id"]) + sequence) % 20
    if bucket == 19:
        return
    total = int(invoice["price"])
    amounts = (total,) if bucket < 16 else (total // 2, total - total // 2)
    deadline = date.fromisoformat(invoice["deadline"])
    for part, amount in enumerate(amounts):
        paid = deadline - timedelta(days=8 - part * 7)
        yield dict(realty_id=int(invoice["realty_id"]), user_id=int(invoice["user_id"]),
                   invoice_deadline=deadline.isoformat(), price=amount, created_at=f"{paid} 12:00:00")


def main():
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    objects = [int(row["id"]) for row in rows("SELECT id FROM dim_realty_dist ORDER BY id")]
    invoices = rows("SELECT realty_id, user_id, tariff_id, gauge_id, price, deadline, "
                    "toStartOfMonth(created_at)::Date AS month FROM fact_invoice_dist")
    bills = {(int(row["realty_id"]), row["month"]): row for row in invoices}
    if not objects or len(bills) != len(objects) * 36:
        raise RuntimeError("Incomplete fixture data; run make setup")
    producer = Producer({"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP"], "enable.idempotence": True,
                         "linger.ms": 20, "batch.num.messages": 4000, "compression.type": "lz4"})
    errors = []

    def delivered(error, _):
        if error:
            errors.append(str(error))

    def publish(prefix, record):
        payload = json.dumps(record, separators=(",", ":")).encode()
        topic = f"{prefix}_shard{(record['realty_id'] - 1) % 3 + 1}"
        while True:
            if errors:
                raise RuntimeError(errors[0])
            try:
                producer.produce(topic, value=payload, on_delivery=delivered)
                break
            except BufferError:
                producer.poll(0.1)

    counters = defaultdict(lambda: [0, 0])
    try:
        for index in range(DAYS):
            if stopping:
                break
            day = START + timedelta(days=index)
            month = day.replace(day=1).isoformat()
            for realty in objects:
                bill = bills[realty, month]
                gauge = int(bill["gauge_id"])
                values = counters[realty, gauge]
                daytime, nighttime = daily_usage(realty, index)
                values[0] += daytime
                values[1] += nighttime
                record = dict(realty_id=realty, user_id=int(bill["user_id"]), tariff_id=int(bill["tariff_id"]),
                              gauge_id=gauge, reading_date=day.isoformat(), day_kw=values[0], night_kw=values[1],
                              created_at=f"{day} 18:00:00")
                if ((realty - 1) * DAYS + index) % 100 in (11, 47, 83):
                    publish("gauges", dict(record, day_kw=values[0] + 1))
                    record["created_at"] = f"{day} 19:00:00"
                publish("gauges", record)
                if (realty - 1) % 28 + 1 == day.day:
                    for payment in payments(bill, day.month):
                        publish("payments", payment)
            producer.poll(0)
    finally:
        if producer.flush(45) or errors:
            raise RuntimeError(f"Undelivered Kafka records: {errors[:1]}")
    print("Producer stopped" if stopping else "Full period delivered")


if __name__ == "__main__":
    main()
