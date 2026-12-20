"""Wait until each lab consumer group has committed its last produced offset."""

import time

from dataset import kafka


def drain():
    end = time.monotonic() + 120
    groups = {f"clickhouse_{stream}_shard{n}" for stream in ("gauges", "payments") for n in range(1, 4)}
    while time.monotonic() < end:
        output = kafka("kafka-consumer-groups", "--describe", "--all-groups")
        offsets = {fields[0]: (fields[5] == "0" or fields[4] == "0") for line in output.splitlines()
                   if len(fields := line.split()) >= 6 and fields[0] in groups}
        if offsets.keys() == groups and all(offsets.values()):
            return
        time.sleep(2)
    raise RuntimeError("Kafka consumers did not reach zero lag")


if __name__ == "__main__":
    drain()
