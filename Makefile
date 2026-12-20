.PHONY: run stop services gen load schema kafka-schema setup teardown streamer-start streamer-stop
.DEFAULT_GOAL = run
COMPOSE := docker compose --env-file .env.local
PYTHON ?= python3

ifneq ($(and $(WSL_DISTRO_NAME),$(filter /mnt/%,$(CURDIR))),)
LAB2_VOLUME ?= $(HOME)/adbs-labs/volume/lab2
export LAB2_VOLUME
endif

run:
	cp .env.local .env
ifdef LAB2_VOLUME
	printf '%s\n' 'LAB2_VOLUME=$(LAB2_VOLUME)' >> .env
endif
	$(COMPOSE) run --rm --no-deps --user 0 --entrypoint sh grafana -c 'chown 472 /var/lib/grafana'
	$(COMPOSE) run --rm --no-deps --user 0 --entrypoint sh prometheus -c 'chown 65534 /prometheus'
	$(COMPOSE) run --rm --no-deps --user 0 --entrypoint sh energosbyt_kafka -c 'chown 1000 /var/lib/kafka/data'
	$(COMPOSE) up -d --build --wait
	$(COMPOSE) build streamer

stop:
	$(COMPOSE) --profile stream down

services:
	$(COMPOSE) ps

gen load schema kafka-schema setup:
	$(PYTHON) scripts/dataset.py $@

streamer-start:
	$(COMPOSE) up -d streamer

streamer-stop:
	$(COMPOSE) stop streamer
	$(PYTHON) scripts/drain.py

teardown:
	$(COMPOSE) rm -sf streamer
	$(PYTHON) scripts/dataset.py teardown
