import json
import os
import secrets
from pathlib import Path

from cryptography.fernet import Fernet


state = Path("/opt/airflow/state")
os.umask(0o077)

if not (state / "fernet.key").exists():
    (state / "fernet.key").write_bytes(Fernet.generate_key())
if not (state / "api.key").exists():
    (state / "api.key").write_text(secrets.token_hex(32))

passwords = {os.environ["AIRFLOW_USER"]: os.environ["AIRFLOW_PASSWORD"]}
(state / "passwords.json").write_text(json.dumps(passwords))

connection = {
    "conn_type": "generic",
    "host": os.environ["CLICKHOUSE_HOST"],
    "port": int(os.environ["CLICKHOUSE_HTTP_PORT"]),
    "schema": os.environ["CLICKHOUSE_DATABASE"],
    "login": os.environ["CLICKHOUSE_USER"],
    "password": os.environ["CLICKHOUSE_PASSWORD"],
}
Path("/tmp/connections.json").write_text(json.dumps({"energosbyt_ch": connection}))
