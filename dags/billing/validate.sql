SELECT
    count() AS rows,
    uniqExact(realty_id) AS objects,
    sum(charged) AS total_charged,
    sum(paid) AS total_paid,
    countIf(empty(address)) AS missing_addresses,
    countIf(debt != toInt64(charged) - toInt64(paid)) AS invalid_debts,
    (SELECT count() FROM fact_invoice_dist
     WHERE toStartOfMonth(subtractMonths(deadline, 1)) = {month:Date}) AS invoices,
    (SELECT sum(price) FROM fact_invoice_dist
     WHERE toStartOfMonth(subtractMonths(deadline, 1)) = {month:Date}) AS invoiced
FROM mart_billing_dist
WHERE billing_month = {month:Date}
