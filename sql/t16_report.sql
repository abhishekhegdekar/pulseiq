-- =====================================================================================
-- Task 16 (PQ-16) - Data cut-off and report stamp
--
-- A report without a date range and a cut-off is a rumour. These two views give every report, and the
-- dashboard, ONE place to read "how fresh is this data?" from, instead of typing a date by hand.
--
-- metrics.t16_feed_freshness   one row per monthly feed: the last date it has data for
-- metrics.t16_report_stamp     one row: the cut-off, the months a report can be built for, and the latest load
--
-- CUT-OFF = the last day of the latest month for which EVERY monthly feed has data (the slowest feed decides).
--   A month where payroll is in but the ledger is not is not complete, so it is not reportable yet.
-- REPORTABLE MONTHS = months that have a payroll budget (the finance tables start in Apr 2025), up to the cut-off.
-- =====================================================================================

CREATE OR REPLACE VIEW metrics.t16_feed_freshness AS
SELECT * FROM (
    SELECT 1 AS sort_order, 'Payroll' AS feed, 'fact_payroll' AS source_table,
           MAX(period_end_date) AS last_date, TRUE AS sets_cutoff FROM wh.fact_payroll
    UNION ALL SELECT 2, 'Headcount', 'fact_headcount_monthly',
           MAX(month_start_date + INTERVAL 1 MONTH - INTERVAL 1 DAY)::DATE, TRUE FROM wh.fact_headcount_monthly
    UNION ALL SELECT 3, 'Attendance', 'fact_attendance_monthly', MAX(period_end_date), TRUE FROM wh.fact_attendance_monthly
    UNION ALL SELECT 4, 'General ledger (closed periods)', 'fact_ledger',
           MAX(strptime(posting_period || '-01', '%Y-%m-%d') + INTERVAL 1 MONTH - INTERVAL 1 DAY)::DATE, TRUE FROM wh.fact_ledger
    -- shown for information only: invoices are not issued every day, and budgets can be set for future months
    UNION ALL SELECT 5, 'Invoices', 'fact_invoice', MAX(invoice_date), FALSE FROM wh.fact_invoice
    UNION ALL SELECT 6, 'Payroll budget', 'budget_payroll_dept_month',
           MAX(month + INTERVAL 1 MONTH - INTERVAL 1 DAY)::DATE, FALSE FROM wh.budget_payroll_dept_month
) t;

CREATE OR REPLACE VIEW metrics.t16_report_stamp AS
WITH f AS (SELECT MIN(date_trunc('month', last_date + INTERVAL 1 DAY) - INTERVAL 1 DAY)::DATE AS cutoff_date
           FROM metrics.t16_feed_freshness WHERE sets_cutoff),   -- a feed ending mid-month counts up to the month end before
     run AS (SELECT run_id, finished_at FROM audit.etl_run_log WHERE status = 'SUCCESS' ORDER BY finished_at DESC LIMIT 1),
     q AS (SELECT SUM(rows_quarantined) AS rows_quarantined, SUM(rows_in) AS rows_loaded
           FROM audit.etl_load_summary WHERE run_id = (SELECT run_id FROM run)),
     d AS (SELECT COUNT(*) AS checks_run, COUNT(*) FILTER (status = 'PASS') AS checks_passed,
                  COUNT(*) FILTER (status = 'FAIL' AND action = 'BLOCK') AS blocking_failures
           FROM dq.v_dq_latest)
SELECT f.cutoff_date,
       (SELECT MIN(month) FROM wh.budget_payroll_dept_month) AS first_report_month,
       LEAST(date_trunc('month', f.cutoff_date)::DATE, (SELECT MAX(month) FROM wh.budget_payroll_dept_month)) AS last_report_month,
       run.run_id AS load_run_id, run.finished_at AS loaded_at,
       q.rows_loaded, q.rows_quarantined, d.checks_run, d.checks_passed, d.blocking_failures
FROM f CROSS JOIN run CROSS JOIN q CROSS JOIN d;
