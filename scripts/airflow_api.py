"""Check the local Airflow API, scheduler, DAG parser and ClickHouse connection."""

import json
import os
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

from dataset import ROOT


DAG_ID = "energosbyt_billing"
DAG_PATH = f"/api/v2/dags/{DAG_ID}"


class Airflow:
    def __init__(self):
        config = dict(
            line.split("=", 1)
            for line in (ROOT / ".env.local").read_text(encoding="utf-8").splitlines()
            if line.startswith("AIRFLOW_")
        )
        port = os.getenv("AIRFLOW_PORT", config["AIRFLOW_PORT"])
        self.url = f"http://127.0.0.1:{port}"
        self.headers = {"Content-Type": "application/json"}
        credentials = {
            "username": os.getenv("AIRFLOW_USER", config["AIRFLOW_USER"]),
            "password": os.getenv("AIRFLOW_PASSWORD", config["AIRFLOW_PASSWORD"]),
        }
        token = self.request("/auth/token", "POST", credentials)["access_token"]
        self.headers["Authorization"] = f"Bearer {token}"

    def request(self, path, method="GET", body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = Request(self.url + path, data=data, headers=self.headers, method=method)
        with urlopen(request, timeout=10) as response:
            return json.load(response)


def wait_for_airflow(timeout=240):
    deadline = time.monotonic() + timeout
    while True:
        try:
            api = Airflow()
            health = api.request("/api/v2/monitor/health")
            for component in ("metadatabase", "scheduler", "dag_processor"):
                if health[component]["status"] != "healthy":
                    raise RuntimeError(f"{component} is not healthy")
            api.request(DAG_PATH)
            api.request("/api/v2/connections/energosbyt_ch")
            return api
        except (URLError, ConnectionError, TimeoutError, RuntimeError) as error:
            if time.monotonic() >= deadline:
                raise SystemExit(f"Airflow did not become ready: {error}") from error
            time.sleep(3)


if __name__ == "__main__":
    airflow = wait_for_airflow()
    print(f"Airflow is ready: {airflow.url}/dags/{DAG_ID}")
