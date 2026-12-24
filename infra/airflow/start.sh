#!/usr/bin/env bash
set -euo pipefail

python /opt/airflow/configure.py
export AIRFLOW__CORE__FERNET_KEY="$(< /opt/airflow/state/fernet.key)"
export AIRFLOW__API__SECRET_KEY="$(< /opt/airflow/state/api.key)"
export AIRFLOW__API_AUTH__JWT_SECRET="$AIRFLOW__API__SECRET_KEY"

airflow db migrate
airflow connections import /tmp/connections.json --overwrite
rm /tmp/connections.json

airflow dag-processor &
airflow scheduler &
airflow api-server --host 0.0.0.0 --port 8080 &
wait -n
exit 1
