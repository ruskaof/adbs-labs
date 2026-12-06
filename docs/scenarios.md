# Проверка кластера

## Контрольное показание и отказ реплики

После `make run` и `make setup`, до запуска полного потока, выполните:

~~~sh
python3 scripts/check_replication.py
curl -sS 'http://localhost:8081/realty/1/readings?date_from=2026-10-01&date_to=2026-10-01'
~~~

Скрипт отправляет следующую строку в `kafka-console-producer` и опрашивает локальную таблицу на каждом узле. Те же действия можно воспроизвести вручную в Bash:

~~~sh
send() {
  docker compose exec -T energosbyt_kafka kafka-console-producer \
    --bootstrap-server localhost:9092 --topic gauges_shard1
}
reading='{"realty_id":1,"user_id":1,"tariff_id":1,"gauge_id":1,"reading_date":"2026-10-01","day_kw":1250,"night_kw":300,"created_at":"2026-10-01 20:00:00"}'
echo "$reading" | send
~~~

Для SQL подключитесь к ch1. Для локальной проверки другой реплики подставьте имя её сервиса.

~~~sh
docker compose exec energosbyt_ch1 sh -c \
  'exec clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --database "$CLICKHOUSE_DB"'
~~~

~~~sql
SELECT day_kw FROM fact_meter_readings FINAL
WHERE realty_id = 1 AND reading_date = '2026-10-01';
~~~

Дождитесь 1250 на ch1 и ch2. На остальных узлах строк с этим ключом нет. Остановите вторую реплику и отправьте исправление.

~~~sh
docker compose stop energosbyt_ch2
echo "$reading" | sed 's/1250/1251/g;s/20:00:00/21:00:00/g' | send
~~~

Повторите SQL на ch1 до появления 1251, затем выполните `docker compose start --wait energosbyt_ch2`. После синхронизации тот же запрос на ch2 возвращает одну строку со значением 1251. HTTP-запрос в начале раздела возвращает эту версию.

## Полный период

~~~sh
make teardown
make setup
make streamer-start
docker wait "$(docker compose --profile stream ps -aq streamer)"
make streamer-stop
docker compose exec energosbyt_kafka kafka-consumer-groups \
  --bootstrap-server localhost:9092 --describe --all-groups
~~~

Для всех шести групп сравните `CURRENT-OFFSET` с `LOG-END-OFFSET`. Проверьте данные на каждой реплике, считая один ключ на объект и дату независимо от фоновых слияний.

~~~sql
SELECT hostName() AS host, uniqExact((realty_id, reading_date)) AS readings,
       uniqExact(realty_id) AS objects
FROM clusterAllReplicas('energosbyt', energosbyt.fact_meter_readings)
GROUP BY host ORDER BY host;
~~~

Проверка начислений и платежей в копейках:

~~~sql
SELECT (SELECT sum(price) FROM fact_payments_dist) AS paid,
       (SELECT sum(price) FROM fact_invoice_dist) AS charged;

SELECT installments, count() AS invoices
FROM (
    SELECT i.realty_id, i.deadline, p.installments AS installments
    FROM fact_invoice_dist AS i GLOBAL LEFT JOIN (
        SELECT realty_id, invoice_deadline, count() AS installments
        FROM fact_payments_dist GROUP BY realty_id, invoice_deadline
    ) AS p ON i.realty_id = p.realty_id AND i.deadline = p.invoice_deadline
)
GROUP BY installments ORDER BY installments;
~~~

На дашборде «ЭнергоСбыт» откройте панель «Потребление по месяцам». Она берёт последнее накопительное показание каждого счётчика в каждом месяце, вычитает предыдущее и складывает расход по объектам. Новый счётчик начинает с нуля. Панель собираемости связывает платежи со счетами по объекту и сроку оплаты. Запросы панелей находятся в [конфигурации дашборда](../infra/grafana/dashboards/energosbyt.json).
