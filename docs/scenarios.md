# Проверка витрины собираемости

Выполните `make run`, `make airflow-wait` и `make setup`. Для воспроизведения сумм из README дождитесь полного прогона продюсера. В [Airflow](http://localhost:8082/dags/energosbyt_billing) включите DAG. Убедитесь, что после старта по расписанию нет активного прогона.

## Первый месяц и бэкфилл

В **Trigger** задайте логическую дату 15.12.2023 00:00 по Москве. После успеха повторите для 15.01.2024 и 15.02.2024. В Grid для каждого прогона выполнены `refresh_billing_month`, `validate_billing`, `pick_path`, `publish`, `summary`. Задача `quarantine` пропущена.

Для проверки откройте клиент ClickHouse из корня проекта.

~~~sh
docker compose exec energosbyt_ch1 sh -c \
  'exec clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --database "$CLICKHOUSE_DB"'
~~~

~~~sql
SELECT billing_month, count(), uniqExact(realty_id), sum(charged), sum(paid),
       sum(debt), groupBitXor(cityHash64(*)) AS checksum
FROM mart_billing_dist
GROUP BY billing_month ORDER BY billing_month;

SELECT partition, sum(rows)
FROM cluster('energosbyt', system.parts)
WHERE database = 'energosbyt' AND table = 'mart_billing' AND active
GROUP BY partition ORDER BY partition;
~~~

Три месяца соответствуют партициям `202311`, `202312`, `202401`. Срок счёта за ноябрь — 10 декабря. При двух платежах сумма счёта учитывается один раз. Для сверки с исходными таблицами:

~~~sql
SELECT sum(price) FROM fact_invoice_dist WHERE deadline = '2023-12-10';
SELECT sum(price) FROM fact_payments_dist WHERE invoice_deadline = '2023-12-10';
~~~

## Повтор и карантин

В Grid выберите ноябрьский прогон и выполните **Clear** для всего прогона. Повторите SQL выше. У всех трёх месяцев совпадают числа строк, суммы и контрольные суммы. Для повторного запуска с той же логической датой используйте Clear, поскольку повторный Trigger с этой датой возвращает HTTP 409.

Выполните `make demo-orphan`. Тестовый платёж объекта 1 приходит через `payments_shard1` со сроком 9 декабря. Счёта с таким сроком у объекта нет. Повторите Clear. Ветка `quarantine` и задача `summary` успешны, `publish` пропущена. В логе сводки одна сирота.

~~~sql
SELECT * FROM bad_payments_dist
WHERE realty_id = 1 AND invoice_deadline = '2023-12-09';
~~~

Ещё один Clear оставляет в карантине одну строку на 12 345 коп. После `make demo-fix` и Clear запрос возвращает ноль строк, выполняется `publish`. Витрина в обоих случаях совпадает с исходной.

Для автоматической проверки этих сценариев на загруженном стенде выполните `python3 scripts/check_billing.py`. Скрипт запускает прогоны через REST API, сверяет начисления и оплату каждого объекта с исходными данными и проверяет повторную отправку в карантин. Для существующих прогонов он использует Clear. В конце восстанавливает исходное состояние паузы DAG.

## Ошибка расчёта

На тестовом стенде временно замените `sum(i.price) AS charged` в [refresh.sql](../dags/billing/refresh.sql) на `sum(i.price) + 1 AS charged`. Выполните Clear ноября. В Grid задача `validate_billing` после двух повторов получает статус Failed. Лог содержит `total_charged=170057260` и `invoiced=170056260`. Верните исходное выражение и повторите Clear, чтобы восстановить корректную партицию.

## Проверка кластера

### Размещение и ключи исходных таблиц

У фактов ключ шардирования `(realty_id - 1) % 3`. Номер топика равен этому значению плюс один. Все события объекта и их версии попадают на один шард. У справочников ключ `(id - 1) % 3` распределяет последовательные идентификаторы равномерно и сохраняет версии записи вместе.

| Таблицы | Ключ сортировки | Причина |
| --- | --- | --- |
| Объекты, счётчики, собственники | `id` | Поиск по идентификатору, замена версии собственника по тому же ключу. |
| Тарифы | `(id, valid_from)` | История хранит отдельную строку для каждого интервала. |
| Привязки | `(realty_id, gauge_id)` | Установка и её аннулирование имеют один ключ и версию. |
| Показания | `(realty_id, reading_date)` | Чтение объекта за период. При корректировке `FINAL` выбирает строку с более поздним `created_at`. |
| Счета | `(realty_id, created_at)` | Выборка счетов объекта по времени. |
| Платежи | `(realty_id, created_at, invoice_deadline)` | Страница платежей объекта в порядке времени, срок связывает платёж со счётом. |

Показания разделены на месячные партиции по `reading_date` для запросов за период. Справочники, привязки, счета и платежи хранятся без дополнительного партиционирования.

### Контрольное показание и отказ реплики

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

### Полный период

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

### Результаты проверки кластера

| Сценарий | Команда или запрос | Результат |
| --- | --- | --- |
| Маршрутизация | `kafka-console-producer --topic gauges_shard1`, затем чтение локальной таблицы на шести узлах | Показание объекта 1 появилось на ch1 и ch2. На ch3–ch6 выборка пустая. |
| Репликация | `clusterAllReplicas('energosbyt', energosbyt.fact_meter_readings)` с подсчётом уникальных пар объект–дата | ch1/ch2 — по 366 064 показания, ch3/ch4 и ch5/ch6 — по 364 968. |
| Корректировка | Повторная отправка с более поздним `created_at`, затем `SELECT day_kw FROM fact_meter_readings FINAL` для объекта и даты | Одна строка, значение изменилось с 1250 на 1251. |
| Чтение через HTTP | `GET /realty/1/readings?date_from=2026-10-01&date_to=2026-10-01` | `count=1`, дневное показание 1251, ночное 300. |
| Отказ второй реплики | `docker compose stop energosbyt_ch2`, отправка корректировки, `docker compose start --wait energosbyt_ch2` | ch1 принял корректировку во время отказа, ch2 получил её после запуска. |
| Собираемость | `sum(price)` по платежам и счетам через `*_dist` | Оплачено 6 195 034 650 из 6 521 018 880 коп. Из 36 000 счетов 5 400 оплачены двумя платежами, 1 800 остались без оплаты. |
| Потребление | Запрос панели «Потребление по месяцам» по накопительным показаниям `fact_meter_readings_dist FINAL` | 36 месяцев, с ноября 2023 по октябрь 2026. По шардам распределены 334, 333 и 333 объекта. |
