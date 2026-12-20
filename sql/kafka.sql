CREATE TABLE IF NOT EXISTS kafka_gauge_readings_shard{N} AS fact_meter_readings
ENGINE = Kafka
SETTINGS kafka_broker_list = 'energosbyt_kafka:9092', kafka_topic_list = 'gauges_shard{N}',
         kafka_group_name = 'clickhouse_gauges_shard{N}', kafka_format = 'JSONEachRow',
         kafka_num_consumers = 1, kafka_max_block_size = 32768;

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_kafka_to_meter_readings_shard{N} TO fact_meter_readings
AS SELECT * FROM kafka_gauge_readings_shard{N};

CREATE TABLE IF NOT EXISTS kafka_payments_shard{N} AS fact_payments
ENGINE = Kafka
SETTINGS kafka_broker_list = 'energosbyt_kafka:9092', kafka_topic_list = 'payments_shard{N}',
         kafka_group_name = 'clickhouse_payments_shard{N}', kafka_format = 'JSONEachRow',
         kafka_num_consumers = 1, kafka_max_block_size = 32768;

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_kafka_to_payments_shard{N} TO fact_payments
AS SELECT * FROM kafka_payments_shard{N};
