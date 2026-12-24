INSERT INTO mart_billing_dist (billing_month, realty_id, address, charged, paid, debt)
SELECT
    {month:Date} AS billing_month,
    i.realty_id,
    r.address,
    sum(i.price) AS charged,
    sum(p.amount) AS paid,
    toInt64(charged) - toInt64(paid) AS debt
FROM fact_invoice_dist AS i
GLOBAL LEFT JOIN (
    SELECT realty_id, invoice_deadline, sum(price) AS amount
    FROM fact_payments_dist
    WHERE toStartOfMonth(subtractMonths(invoice_deadline, 1)) = {month:Date}
    GROUP BY realty_id, invoice_deadline
) AS p ON i.realty_id = p.realty_id AND i.deadline = p.invoice_deadline
GLOBAL LEFT JOIN dim_realty_dist AS r ON i.realty_id = r.id
WHERE toStartOfMonth(subtractMonths(i.deadline, 1)) = {month:Date}
GROUP BY i.realty_id, r.address
