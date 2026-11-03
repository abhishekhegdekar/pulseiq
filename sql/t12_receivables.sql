-- =====================================================================================
-- Task 12 (PQ-12) - Invoices, receivables and cash flow
--
-- OPEN INVOICES: only status SENT, OVERDUE and PARTIALLY_PAID are open.
--   DRAFT is not open: it was never issued, so its balance_due (one invoice, Rs 10,28,724) is left out.
--   PAID and CANCELLED are closed. The over-paid invoice INV-00385 (DQ-C07) is already out of the clean layer.
--
-- AGEING is measured in days past the due date at the report date (30 Sep 2026, the last ledger date).
--   Bucket 0-30 also holds invoices that are not due yet (0 days past due); the page shows that part separately.
--
-- DAYS TO PAY = last payment date - invoice date, for PAID invoices only.
--   Open invoices are not included, so the average is the best case for a slow client, not the worst.
--
-- CASH comes from the bank account in the ledger (1001), because that is what actually moved. The opening
--   balance on 1 Apr 2025 is not cash in; it is the starting point of the closing balance.
-- =====================================================================================

CREATE OR REPLACE VIEW clean.t12_open_invoice AS
WITH r AS (SELECT MAX(entry_date) AS report_date FROM wh.fact_ledger)
SELECT i.invoice_id, i.client_id, i.status, i.due_date, i.balance_due, r.report_date,
       GREATEST(r.report_date - i.due_date, 0) AS days_past_due,
       CASE WHEN r.report_date - i.due_date <= 30 THEN '0-30'
            WHEN r.report_date - i.due_date <= 60 THEN '31-60'
            WHEN r.report_date - i.due_date <= 90 THEN '61-90'
            ELSE '90+' END AS bucket
FROM clean.fact_invoice i CROSS JOIN r
WHERE i.status IN ('SENT', 'OVERDUE', 'PARTIALLY_PAID');

CREATE OR REPLACE VIEW metrics.t12_ageing_buckets AS
WITH b(sort_order, bucket) AS (VALUES (1, '0-30'), (2, '31-60'), (3, '61-90'), (4, '90+'))
SELECT b.sort_order, b.bucket, COUNT(o.invoice_id) AS invoices,
       COALESCE(SUM(o.balance_due), 0) AS open_amount,
       COALESCE(SUM(o.balance_due) FILTER (o.days_past_due = 0), 0) AS not_yet_due,
       COALESCE(SUM(o.balance_due) FILTER (o.days_past_due > 0), 0) AS past_due
FROM b LEFT JOIN clean.t12_open_invoice o USING (bucket)
GROUP BY ALL;

-- Slowest payers, measured against each client's own agreed terms
CREATE OR REPLACE VIEW metrics.t12_client_days_to_pay AS
SELECT c.client_id, c.client_name, c.payment_behaviour, c.payment_terms_days,
       COUNT(*) AS paid_invoices, ROUND(SUM(i.total_amount), 2) AS billed_and_paid,
       ROUND(AVG(i.days_to_pay), 1) AS avg_days_to_pay,
       ROUND(AVG(i.days_to_pay) - c.payment_terms_days, 1) AS days_over_terms
FROM clean.fact_invoice i JOIN wh.dim_client c USING (client_id)
WHERE i.status = 'PAID'
GROUP BY 1, 2, 3, 4;

-- Collections priority list: big and old first (per client, from the open invoices)
CREATE OR REPLACE VIEW metrics.t12_collection_priority AS
SELECT c.client_id, c.client_name, c.payment_behaviour, c.payment_terms_days,
       COUNT(*) FILTER (o.days_past_due > 0) AS overdue_invoices,
       SUM(o.balance_due) FILTER (o.days_past_due > 0) AS overdue_amount,
       MAX(o.days_past_due) AS oldest_days_past_due,
       SUM(o.balance_due) FILTER (o.days_past_due > 60) AS older_than_60_days,
       SUM(o.balance_due) AS total_open
FROM clean.t12_open_invoice o JOIN wh.dim_client c USING (client_id)
GROUP BY ALL
HAVING COUNT(*) FILTER (o.days_past_due > 0) > 0;

-- Cash in and out of the bank account per month, by what caused it
CREATE OR REPLACE VIEW metrics.t12_cash_month AS
WITH x AS (
    SELECT strptime(posting_period, '%Y-%m')::DATE AS month,
           SUM(debit)  FILTER (source_type = 'INVOICE_PAYMENT')      AS client_receipts,
           SUM(debit)  FILTER (source_type = 'INTEREST')             AS interest_received,
           SUM(credit) FILTER (source_type = 'SALARY_PAYMENT')       AS salaries_paid,
           SUM(credit) FILTER (source_type = 'STATUTORY_REMITTANCE') AS statutory_paid,
           SUM(credit) FILTER (source_type = 'EXPENSE_PAYMENT')      AS vendors_paid,
           SUM(credit) FILTER (source_type = 'GST_SETTLEMENT')       AS gst_paid,
           SUM(credit) FILTER (source_type = 'BANK_CHARGES')         AS bank_charges,
           SUM(debit)  FILTER (source_type <> 'OPENING')             AS cash_in,
           SUM(credit)                                               AS cash_out,
           SUM(signed_amount_debit_positive)                         AS movement_with_opening
    FROM wh.fact_ledger WHERE account_code = 1001 GROUP BY 1)
SELECT month, ROUND(COALESCE(client_receipts, 0), 2) AS client_receipts,
       ROUND(COALESCE(interest_received, 0), 2) AS interest_received,
       ROUND(COALESCE(salaries_paid, 0), 2) AS salaries_paid, ROUND(COALESCE(statutory_paid, 0), 2) AS statutory_paid,
       ROUND(COALESCE(vendors_paid, 0), 2) AS vendors_paid, ROUND(COALESCE(gst_paid, 0), 2) AS gst_paid,
       ROUND(COALESCE(bank_charges, 0), 2) AS bank_charges,
       ROUND(cash_in, 2) AS cash_in, ROUND(cash_out, 2) AS cash_out, ROUND(cash_in - cash_out, 2) AS net_cash,
       ROUND(SUM(movement_with_opening) OVER (ORDER BY month), 2) AS closing_bank
FROM x;

-- Checked totals shown on the page
CREATE OR REPLACE VIEW metrics.t12_checks AS
WITH x(sort_order, check_name, value_a, value_b) AS (
    SELECT 1, 'Ageing buckets add up to total open receivables',
           (SELECT SUM(open_amount) FROM metrics.t12_ageing_buckets)::DOUBLE,
           (SELECT SUM(balance_due) FROM clean.fact_invoice WHERE status IN ('SENT', 'OVERDUE', 'PARTIALLY_PAID'))::DOUBLE
    UNION ALL SELECT 2, 'Open invoices vs ledger receivables account 1100',
           (SELECT SUM(open_amount) FROM metrics.t12_ageing_buckets)::DOUBLE,
           (SELECT SUM(signed_amount_debit_positive) FROM wh.fact_ledger WHERE account_code = 1100)
    UNION ALL SELECT 3, 'Past-due amount vs governed metric M21',
           (SELECT SUM(past_due) FROM metrics.t12_ageing_buckets)::DOUBLE,
           (SELECT SUM(overdue_amount) FROM metrics.m21_overdue_receivables)::DOUBLE
    UNION ALL SELECT 4, 'Client receipts in the bank vs fact_invoice_payment',
           (SELECT SUM(client_receipts) FROM metrics.t12_cash_month),
           (SELECT SUM(amount) FROM wh.fact_invoice_payment)
    UNION ALL SELECT 5, 'Opening bank + cash in - cash out vs closing bank',
           (SELECT SUM(debit) FROM wh.fact_ledger WHERE account_code = 1001 AND source_type = 'OPENING')
             + (SELECT SUM(net_cash) FROM metrics.t12_cash_month),
           (SELECT closing_bank FROM metrics.t12_cash_month ORDER BY month DESC LIMIT 1))
SELECT sort_order, check_name, ROUND(value_a, 2) AS value_a, ROUND(value_b, 2) AS value_b,
       ROUND(value_a - value_b, 2) AS difference,
       CASE WHEN ABS(value_a - value_b) <= 0.01 THEN 'TIES' ELSE 'DIFFERENCE' END AS status
FROM x;
