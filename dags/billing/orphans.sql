SELECT p.realty_id, p.user_id, p.price, p.invoice_deadline, p.created_at
FROM fact_payments_dist AS p
GLOBAL LEFT ANTI JOIN (
    SELECT realty_id, deadline FROM fact_invoice_dist
    WHERE toStartOfMonth(subtractMonths(deadline, 1)) = {month:Date}
) AS i ON p.realty_id = i.realty_id AND p.invoice_deadline = i.deadline
WHERE toStartOfMonth(subtractMonths(p.invoice_deadline, 1)) = {month:Date}
