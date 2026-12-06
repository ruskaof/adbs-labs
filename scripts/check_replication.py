"""Exercise shard 1 on a running lab cluster before the full producer run."""
import json
import subprocess
import time

from dataset import COMPOSE, run_sql


def send(day_kw, hour):
    message = dict(realty_id=1, user_id=1, tariff_id=1, gauge_id=1, reading_date="2026-10-01",
                   day_kw=day_kw, night_kw=300, created_at=f"2026-10-01 {hour}:00:00")
    subprocess.run(COMPOSE + ["exec", "-T", "energosbyt_kafka", "kafka-console-producer",
                   "--bootstrap-server", "localhost:9092", "--topic", "gauges_shard1"],
                   input=json.dumps(message) + "\n", text=True, timeout=30, check=True)


def expect(node, expected):
    sql = "SELECT day_kw FROM fact_meter_readings FINAL WHERE realty_id=1 AND reading_date='2026-10-01'"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if run_sql(sql, node=node) == expected:
            return
        time.sleep(1)
    raise RuntimeError(f"ch{node} failed to converge to {expected!r}")


if __name__ == "__main__":
    send(1250, 20)
    for node in range(1, 7):
        expect(node, "1250" if node <= 2 else "")
    print("Original reading on ch1 and ch2 only", flush=True)
    subprocess.run(COMPOSE + ["stop", "energosbyt_ch2"], check=True)
    try:
        send(1251, 21)
        expect(1, "1251")
        print("Correction consumed with ch2 stopped", flush=True)
    finally:
        subprocess.run(COMPOSE + ["start", "--wait", "energosbyt_ch2"], check=True)
    expect(2, "1251")
    print("Replica caught up; one current reading", flush=True)
