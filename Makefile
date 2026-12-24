.PHONY: run stop services gen load schema kafka-schema setup teardown streamer-start streamer-stop airflow-wait demo-orphan demo-fix
.DEFAULT_GOAL = run
COMPOSE := docker compose --env-file .env.local
PYTHON ?= python3

ifneq ($(and $(WSL_DISTRO_NAME),$(filter /mnt/%,$(CURDIR))),)
LAB3_VOLUME ?= $(HOME)/adbs-labs/volume/lab3
export LAB3_VOLUME
endif

run:
	cp .env.local .env
ifdef LAB3_VOLUME
	printf '%s\n' 'LAB3_VOLUME=$(LAB3_VOLUME)' >> .env
endif
	$(COMPOSE) run --rm --no-deps --user 0 --entrypoint sh grafana -c 'chown 472 /var/lib/grafana'
	$(COMPOSE) run --rm --no-deps --user 0 --entrypoint sh prometheus -c 'chown 65534 /prometheus'
	$(COMPOSE) run --rm --no-deps --user 0 --entrypoint sh energosbyt_kafka -c 'chown 1000 /var/lib/kafka/data'
	$(COMPOSE) build app energosbyt_airflow streamer
	$(COMPOSE) run --rm --no-deps --user 0 --entrypoint sh energosbyt_airflow -c 'chown 50000:0 /opt/airflow/state /opt/airflow/logs'
	$(COMPOSE) up -d --wait

stop:
	$(COMPOSE) --profile stream down

services:
	$(COMPOSE) ps

gen load schema kafka-schema setup:
	$(PYTHON) scripts/dataset.py $@

airflow-wait:
	$(PYTHON) scripts/airflow_api.py

demo-orphan demo-fix:
	$(PYTHON) scripts/demo_payment.py $@

streamer-start:
	$(COMPOSE) up -d streamer

streamer-stop:
	$(COMPOSE) stop streamer
	$(PYTHON) scripts/drain.py

teardown:
	$(COMPOSE) rm -sf streamer
	$(PYTHON) scripts/dataset.py teardown
