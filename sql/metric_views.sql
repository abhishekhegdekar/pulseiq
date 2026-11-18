-- =====================================================================================
-- Task 4 (PQ-04) - Governed metric layer
-- One view per official metric (metric_dictionary, 28 metrics), written ONCE.
-- Every dashboard reads these views and nothing else.
--
-- Rules followed by every view
--   * named after its metric id:  m01_headcount, m02_hires ...
--   * reads the CLEAN layer (rows proven bad by the quality checks are left out) and the warehouse dims
--   * department always comes from the employee version (employee_key), so history is respected
--   * views that show groups carry group_size and min_group_size, and NEVER return a row whose
--     group is smaller than the minimum in metric_dictionary (privacy rule, checked by DQ-C14)
-- Run with:  python -m pipeline.metrics
-- =====================================================================================

CREATE SCHEMA IF NOT EXISTS clean;
CREATE SCHEMA IF NOT EXISTS metrics;

-- -------------------------------------------------------------------------------------
-- CLEAN LAYER: the warehouse minus the rows the quality gatekeeper excluded
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.fact_payroll AS
SELECT * FROM wh.fact_payroll
WHERE payroll_item_id NOT IN (SELECT record_id FROM dq.dq_exceptions WHERE check_id IN ('DQ-C03', 'DQ-C04'));

CREATE OR REPLACE VIEW clean.fact_attendance_monthly AS
SELECT * FROM wh.fact_attendance_monthly
WHERE attendance_fact_id NOT IN (SELECT record_id FROM dq.dq_exceptions WHERE check_id IN ('DQ-C04', 'DQ-C05'));

CREATE OR REPLACE VIEW clean.fact_invoice AS
SELECT * FROM wh.fact_invoice
WHERE invoice_id NOT IN (SELECT record_id FROM dq.dq_exceptions WHERE check_id = 'DQ-C07');

CREATE OR REPLACE VIEW clean.fact_task AS
SELECT * FROM wh.fact_task
WHERE task_id NOT IN (SELECT record_id FROM dq.dq_exceptions WHERE check_id IN ('DQ-C04', 'DQ-C09'));

CREATE OR REPLACE VIEW clean.fact_attrition_risk AS
SELECT * FROM wh.fact_attrition_risk
WHERE prediction_id NOT IN (SELECT record_id FROM dq.dq_exceptions WHERE check_id IN ('DQ-C04', 'DQ-C11'));

CREATE OR REPLACE VIEW clean.fact_anomaly AS
SELECT * FROM wh.fact_anomaly
WHERE result_id NOT IN (SELECT record_id FROM dq.dq_exceptions WHERE check_id IN ('DQ-C04', 'DQ-C11'));

-- Minimum group size per metric, read from the dictionary ("5 tasks" -> 5, blank -> 0)
CREATE OR REPLACE VIEW metrics.metric_min_group AS
SELECT metric_id,
       COALESCE(TRY_CAST(regexp_extract(CAST(minimum_group_size AS VARCHAR), '\d+') AS INTEGER), 0) AS min_group_size
FROM raw.metric_dictionary;

-- Month-end snapshot of every employee: the version valid on the last day of each month
CREATE OR REPLACE VIEW clean.employee_month_end AS
SELECT DISTINCT ON (m.month_start_date, e.employee_id)
       m.month_start_date AS month, m.month_end_date, e.employee_id, e.employee_key, e.department_id,
       e.work_location, l.city_tier, e.work_mode, e.job_level
FROM (SELECT DISTINCT month_start_date, month_end_date FROM wh.dim_date
      WHERE month_end_date <= (SELECT MAX(month_start_date) + INTERVAL 1 MONTH - INTERVAL 1 DAY
                               FROM wh.fact_headcount_monthly)) m
JOIN wh.dim_employee e
  ON m.month_end_date BETWEEN e.valid_from AND e.valid_to
 AND e.hire_date <= m.month_end_date
 AND (e.exit_date IS NULL OR e.exit_date > m.month_end_date)
LEFT JOIN wh.dim_location l ON l.work_location = e.work_location
ORDER BY m.month_start_date, e.employee_id, e.employee_key DESC;


-- =====================================================================================
-- PEOPLE (M01 - M06)  source: fact_headcount_monthly (+ dim_employee for mix views)
-- =====================================================================================

-- M01 Headcount: active employees on the last day of the month
CREATE OR REPLACE VIEW metrics.m01_headcount AS
SELECT h.month_start_date AS month, h.department_id, d.department_name,
       h.headcount_end AS headcount,
       h.headcount_end AS group_size, g.min_group_size
FROM wh.fact_headcount_monthly h
JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M01') g
WHERE h.headcount_end >= g.min_group_size;

-- M01 at company level (no small groups possible, but the rule is still applied)
CREATE OR REPLACE VIEW metrics.m01_headcount_company AS
SELECT month_start_date AS month, SUM(headcount_end) AS headcount, SUM(headcount_start) AS headcount_start,
       SUM(headcount_end) AS group_size, MAX(g.min_group_size) AS min_group_size
FROM wh.fact_headcount_monthly
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M01') g
GROUP BY 1 HAVING SUM(headcount_end) >= MAX(g.min_group_size);

-- M01 split by location tier and by work mode (department x month x group)
CREATE OR REPLACE VIEW metrics.m01_headcount_by_location_tier AS
SELECT s.month, s.department_id, d.department_name, s.city_tier,
       COUNT(DISTINCT s.employee_id) AS headcount,
       COUNT(DISTINCT s.employee_id) AS group_size, MAX(g.min_group_size) AS min_group_size
FROM clean.employee_month_end s
JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M01') g
GROUP BY ALL HAVING COUNT(DISTINCT s.employee_id) >= MAX(g.min_group_size);

CREATE OR REPLACE VIEW metrics.m01_headcount_by_location_tier_company AS
SELECT s.month, s.city_tier, COUNT(DISTINCT s.employee_id) AS headcount,
       COUNT(DISTINCT s.employee_id) AS group_size, MAX(g.min_group_size) AS min_group_size
FROM clean.employee_month_end s
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M01') g
GROUP BY ALL HAVING COUNT(DISTINCT s.employee_id) >= MAX(g.min_group_size);

CREATE OR REPLACE VIEW metrics.m01_headcount_by_work_mode AS
SELECT s.month, s.department_id, d.department_name, s.work_mode,
       COUNT(DISTINCT s.employee_id) AS headcount,
       COUNT(DISTINCT s.employee_id) AS group_size, MAX(g.min_group_size) AS min_group_size
FROM clean.employee_month_end s
JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M01') g
GROUP BY ALL HAVING COUNT(DISTINCT s.employee_id) >= MAX(g.min_group_size);

CREATE OR REPLACE VIEW metrics.m01_headcount_by_work_mode_company AS
SELECT s.month, s.work_mode, COUNT(DISTINCT s.employee_id) AS headcount,
       COUNT(DISTINCT s.employee_id) AS group_size, MAX(g.min_group_size) AS min_group_size
FROM clean.employee_month_end s
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M01') g
GROUP BY ALL HAVING COUNT(DISTINCT s.employee_id) >= MAX(g.min_group_size);

-- M02 Hires (group = the department's people that month)
CREATE OR REPLACE VIEW metrics.m02_hires AS
SELECT h.month_start_date AS month, h.department_id, d.department_name, h.hires,
       h.headcount_end AS group_size, g.min_group_size
FROM wh.fact_headcount_monthly h JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M02') g
WHERE h.headcount_end >= g.min_group_size;

-- M03 Exits
CREATE OR REPLACE VIEW metrics.m03_exits AS
SELECT h.month_start_date AS month, h.department_id, d.department_name, h.exits,
       h.headcount_end AS group_size, g.min_group_size
FROM wh.fact_headcount_monthly h JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M03') g
WHERE h.headcount_end >= g.min_group_size;

-- Company-level hires and exits (all departments, used for KPI cards)
CREATE OR REPLACE VIEW metrics.m02_m03_hires_exits_company AS
SELECT month_start_date AS month, SUM(hires) AS hires, SUM(exits) AS exits, SUM(voluntary_exits) AS voluntary_exits,
       SUM(headcount_end) AS group_size, 5 AS min_group_size
FROM wh.fact_headcount_monthly GROUP BY 1;

-- M04 Attrition rate (monthly) = exits / headcount at the START of the month x 100   (dictionary definition)
CREATE OR REPLACE VIEW metrics.m04_attrition_rate_monthly AS
SELECT h.month_start_date AS month, h.department_id, d.department_name, h.exits, h.headcount_start,
       ROUND(100.0 * h.exits / NULLIF(h.headcount_start, 0), 2) AS attrition_rate_pct,
       h.headcount_start AS group_size, g.min_group_size
FROM wh.fact_headcount_monthly h JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M04') g
WHERE h.headcount_start >= g.min_group_size;

CREATE OR REPLACE VIEW metrics.m04_attrition_rate_monthly_company AS
SELECT month_start_date AS month, SUM(exits) AS exits, SUM(headcount_start) AS headcount_start,
       ROUND(100.0 * SUM(exits) / NULLIF(SUM(headcount_start), 0), 2) AS attrition_rate_pct
FROM wh.fact_headcount_monthly GROUP BY 1;

-- M05 Attrition rate (rolling 12 months) = exits in last 12 months / average headcount_end of those months x 100
CREATE OR REPLACE VIEW metrics.m05_attrition_rate_rolling_12m AS
WITH w AS (
    SELECT month_start_date AS month, department_id,
           SUM(exits) OVER win AS exits_12m,
           AVG(headcount_end) OVER win AS avg_headcount_12m,
           COUNT(*) OVER win AS months_in_window
    FROM wh.fact_headcount_monthly
    WINDOW win AS (PARTITION BY department_id ORDER BY month_start_date ROWS BETWEEN 11 PRECEDING AND CURRENT ROW))
SELECT w.month, w.department_id, d.department_name, w.exits_12m, ROUND(w.avg_headcount_12m, 1) AS avg_headcount_12m,
       ROUND(100.0 * w.exits_12m / NULLIF(w.avg_headcount_12m, 0), 2) AS attrition_rate_12m_pct,
       ROUND(w.avg_headcount_12m) AS group_size, g.min_group_size
FROM w JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M05') g
WHERE w.months_in_window = 12 AND ROUND(w.avg_headcount_12m) >= g.min_group_size;

CREATE OR REPLACE VIEW metrics.m05_attrition_rate_rolling_12m_company AS
WITH m AS (SELECT month_start_date AS month, SUM(exits) AS exits, SUM(headcount_end) AS headcount_end
           FROM wh.fact_headcount_monthly GROUP BY 1),
w AS (SELECT month, SUM(exits) OVER win AS exits_12m, AVG(headcount_end) OVER win AS avg_headcount_12m,
             COUNT(*) OVER win AS months_in_window
      FROM m WINDOW win AS (ORDER BY month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW))
SELECT month, exits_12m, ROUND(avg_headcount_12m, 1) AS avg_headcount_12m,
       ROUND(100.0 * exits_12m / NULLIF(avg_headcount_12m, 0), 2) AS attrition_rate_12m_pct
FROM w WHERE months_in_window = 12;

-- M06 Voluntary attrition rate (rolling 12 months)
CREATE OR REPLACE VIEW metrics.m06_voluntary_attrition_rate AS
WITH w AS (
    SELECT month_start_date AS month, department_id,
           SUM(voluntary_exits) OVER win AS voluntary_exits_12m,
           AVG(headcount_end) OVER win AS avg_headcount_12m,
           COUNT(*) OVER win AS months_in_window
    FROM wh.fact_headcount_monthly
    WINDOW win AS (PARTITION BY department_id ORDER BY month_start_date ROWS BETWEEN 11 PRECEDING AND CURRENT ROW))
SELECT w.month, w.department_id, d.department_name, w.voluntary_exits_12m, ROUND(w.avg_headcount_12m, 1) AS avg_headcount_12m,
       ROUND(100.0 * w.voluntary_exits_12m / NULLIF(w.avg_headcount_12m, 0), 2) AS voluntary_attrition_12m_pct,
       ROUND(w.avg_headcount_12m) AS group_size, g.min_group_size
FROM w JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M06') g
WHERE w.months_in_window = 12 AND ROUND(w.avg_headcount_12m) >= g.min_group_size;


-- =====================================================================================
-- PAYROLL (M07 - M12, M15)  source: clean.fact_payroll, department via employee_key
-- =====================================================================================
CREATE OR REPLACE VIEW clean.payroll_dept_month AS
SELECT date_trunc('month', p.period_end_date)::DATE AS month, e.department_id,
       COUNT(DISTINCT p.employee_id) AS employees_paid,
       SUM(p.gross_pay) AS gross_pay, SUM(p.net_pay) AS net_pay, SUM(p.employer_cost) AS employer_cost,
       SUM(p.overtime_pay) AS overtime_pay, SUM(p.variable_pay) AS variable_pay, SUM(p.lop_days) AS lop_days
FROM clean.fact_payroll p
JOIN wh.dim_employee e ON e.employee_key = p.employee_key
GROUP BY 1, 2;

-- M07 Gross pay
CREATE OR REPLACE VIEW metrics.m07_gross_pay AS
SELECT p.month, p.department_id, d.department_name, ROUND(p.gross_pay, 2) AS gross_pay,
       p.employees_paid AS group_size, g.min_group_size
FROM clean.payroll_dept_month p JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M07') g
WHERE p.employees_paid >= g.min_group_size;

-- M08 Net pay
CREATE OR REPLACE VIEW metrics.m08_net_pay AS
SELECT p.month, p.department_id, d.department_name, ROUND(p.net_pay, 2) AS net_pay,
       p.employees_paid AS group_size, g.min_group_size
FROM clean.payroll_dept_month p JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M08') g
WHERE p.employees_paid >= g.min_group_size;

-- M09 Payroll cost (employer cost)
CREATE OR REPLACE VIEW metrics.m09_payroll_cost AS
SELECT p.month, p.department_id, d.department_name, ROUND(p.employer_cost, 2) AS employer_cost,
       p.employees_paid AS group_size, g.min_group_size
FROM clean.payroll_dept_month p JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M09') g
WHERE p.employees_paid >= g.min_group_size;

CREATE OR REPLACE VIEW metrics.m09_payroll_cost_company AS
SELECT month, SUM(employees_paid) AS employees_paid, ROUND(SUM(gross_pay), 2) AS gross_pay,
       ROUND(SUM(net_pay), 2) AS net_pay, ROUND(SUM(employer_cost), 2) AS employer_cost
FROM clean.payroll_dept_month GROUP BY 1;

-- M10 Cost per head = employer cost / employees paid
CREATE OR REPLACE VIEW metrics.m10_cost_per_head AS
SELECT p.month, p.department_id, d.department_name, p.employees_paid,
       ROUND(ROUND(p.employer_cost, 2) / NULLIF(p.employees_paid, 0), 2) AS cost_per_head,
       -- the total is rounded to the paisa BEFORE dividing: DuckDB adds in parallel, so an unrounded float total can
       -- differ in its last binary digit between runs and flip the paisa of a result that ends in exactly half a paisa
       p.employees_paid AS group_size, g.min_group_size
FROM clean.payroll_dept_month p JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M10') g
WHERE p.employees_paid >= g.min_group_size;

-- M11 Overtime share = overtime pay / employer cost x 100
CREATE OR REPLACE VIEW metrics.m11_overtime_share AS
SELECT p.month, p.department_id, d.department_name,
       ROUND(100.0 * p.overtime_pay / NULLIF(p.employer_cost, 0), 2) AS overtime_share_pct,
       p.employees_paid AS group_size, g.min_group_size
FROM clean.payroll_dept_month p JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M11') g
WHERE p.employees_paid >= g.min_group_size;

-- M12 Variable pay share = variable pay / gross pay x 100
CREATE OR REPLACE VIEW metrics.m12_variable_pay_share AS
SELECT p.month, p.department_id, d.department_name,
       ROUND(100.0 * p.variable_pay / NULLIF(p.gross_pay, 0), 2) AS variable_pay_share_pct,
       p.employees_paid AS group_size, g.min_group_size
FROM clean.payroll_dept_month p JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M12') g
WHERE p.employees_paid >= g.min_group_size;

-- M15 Leave without pay days
CREATE OR REPLACE VIEW metrics.m15_lop_days AS
SELECT p.month, p.department_id, d.department_name, p.lop_days,
       p.employees_paid AS group_size, g.min_group_size
FROM clean.payroll_dept_month p JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M15') g
WHERE p.employees_paid >= g.min_group_size;


-- =====================================================================================
-- ATTENDANCE (M13 - M14)  source: clean.fact_attendance_monthly
-- =====================================================================================
CREATE OR REPLACE VIEW clean.attendance_dept_month AS
SELECT date_trunc('month', a.period_end_date)::DATE AS month, e.department_id,
       COUNT(DISTINCT a.employee_id) AS employees,
       SUM(a.present_days) AS present_days, SUM(a.half_days_unpaid) AS half_days_unpaid,
       SUM(a.scheduled_days) AS scheduled_days, SUM(a.late_arrivals) AS late_arrivals
FROM clean.fact_attendance_monthly a
JOIN wh.dim_employee e ON e.employee_key = a.employee_key
GROUP BY 1, 2;

-- M13 Attendance rate = (present days + 0.5 x unpaid half days) / scheduled days
CREATE OR REPLACE VIEW metrics.m13_attendance_rate AS
SELECT a.month, a.department_id, d.department_name,
       ROUND((a.present_days + 0.5 * a.half_days_unpaid) / NULLIF(a.scheduled_days, 0), 4) AS attendance_rate,
       a.employees AS group_size, g.min_group_size
FROM clean.attendance_dept_month a JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M13') g
WHERE a.employees >= g.min_group_size;

-- M14 Late arrival rate = late check-ins / present days
CREATE OR REPLACE VIEW metrics.m14_late_arrival_rate AS
SELECT a.month, a.department_id, d.department_name,
       ROUND(a.late_arrivals / NULLIF(a.present_days, 0), 4) AS late_arrival_rate,
       a.employees AS group_size, g.min_group_size
FROM clean.attendance_dept_month a JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M14') g
WHERE a.employees >= g.min_group_size;


-- =====================================================================================
-- FINANCE (M16 - M21)  source: fact_ledger, clean.fact_invoice   (company level, no small groups)
-- In the ledger, debits are positive; income is a credit, so income = -SUM(signed amount).
-- =====================================================================================
CREATE OR REPLACE VIEW clean.ledger_month AS
SELECT strptime(posting_period, '%Y-%m')::DATE AS month,
       -SUM(signed_amount_debit_positive) FILTER (account_code BETWEEN 4001 AND 4004) AS revenue,
       -SUM(signed_amount_debit_positive) FILTER (account_code BETWEEN 4000 AND 5999) AS net_profit,
        SUM(signed_amount_debit_positive) FILTER (account_code BETWEEN 5001 AND 5005) AS payroll_cost_ledger
FROM wh.fact_ledger GROUP BY 1;

-- M16 Revenue (accounts 4001-4004, excludes GST and interest income)
CREATE OR REPLACE VIEW metrics.m16_revenue AS
SELECT month, ROUND(revenue, 2) AS revenue FROM clean.ledger_month;

-- M17 Net profit (all 4xxx income less all 5xxx expense; interest income 4900 included)
CREATE OR REPLACE VIEW metrics.m17_net_profit AS
SELECT month, ROUND(net_profit, 2) AS net_profit FROM clean.ledger_month;

-- M18 Operating margin = net profit / revenue x 100
CREATE OR REPLACE VIEW metrics.m18_operating_margin AS
SELECT month, ROUND(100.0 * net_profit / NULLIF(revenue, 0), 2) AS operating_margin_pct FROM clean.ledger_month;

-- M19 Payroll as % of revenue (ledger payroll accounts 5001-5005, as the caveat says)
CREATE OR REPLACE VIEW metrics.m19_payroll_pct_of_revenue AS
SELECT month, ROUND(payroll_cost_ledger, 2) AS payroll_cost, ROUND(revenue, 2) AS revenue,
       ROUND(100.0 * payroll_cost_ledger / NULLIF(revenue, 0), 2) AS payroll_pct_of_revenue
FROM clean.ledger_month;

-- M20 Days sales outstanding = closing receivables / credit sales incl. GST of the last 90 days x 90
--     receivables = balance of account 1100 at month end; credit sales = invoices debited to 1100
CREATE OR REPLACE VIEW metrics.m20_dso AS
WITH m AS (SELECT DISTINCT month_start_date AS month, month_end_date FROM wh.dim_date
           -- only months that have a full 90 days of ledger history behind them
           WHERE month_end_date - INTERVAL 89 DAY >= (SELECT MIN(entry_date) FROM wh.fact_ledger)
             AND month_start_date <= (SELECT MAX(entry_date) FROM wh.fact_ledger))
, x AS (
    SELECT m.month,
           (SELECT SUM(signed_amount_debit_positive) FROM wh.fact_ledger
            WHERE account_code = 1100 AND entry_date <= m.month_end_date) AS closing_receivables,
           (SELECT SUM(debit) FROM wh.fact_ledger
            WHERE account_code = 1100 AND source_type = 'INVOICE'
              AND entry_date > m.month_end_date - INTERVAL 90 DAY AND entry_date <= m.month_end_date) AS credit_sales_90d
    FROM m)
SELECT month, ROUND(closing_receivables, 2) AS closing_receivables, ROUND(credit_sales_90d, 2) AS credit_sales_90d,
       ROUND(90.0 * closing_receivables / NULLIF(credit_sales_90d, 0), 1) AS dso_days
FROM x;

-- M21 Overdue receivables at the report date (dataset cut-off = last ledger date), by client
CREATE OR REPLACE VIEW metrics.m21_overdue_receivables AS
WITH r AS (SELECT MAX(entry_date) AS report_date FROM wh.fact_ledger)
SELECT r.report_date, i.client_id, c.client_name,
       COUNT(*) AS overdue_invoices, ROUND(SUM(i.balance_due), 2) AS overdue_amount
FROM clean.fact_invoice i CROSS JOIN r
JOIN wh.dim_client c USING (client_id)
WHERE i.due_date < r.report_date AND i.balance_due > 0 AND i.status NOT IN ('DRAFT', 'CANCELLED')
GROUP BY ALL;


-- =====================================================================================
-- TEAMS (M22 - M25)  source: clean.fact_task, grain team x sprint, minimum 5 tasks
-- =====================================================================================
CREATE OR REPLACE VIEW clean.task_team_sprint AS
SELECT t.team_id, tm.team_name, t.sprint_id, s.sprint_name, s.end_date AS sprint_end_date,
       COUNT(*) FILTER (t.status <> 'Cancelled') AS planned_tasks,
       COUNT(*) FILTER (t.status = 'Done') AS done_tasks,
       COUNT(*) FILTER (t.status = 'Done' AND t.completed_on_time = 'Y') AS on_time_tasks,
       SUM(t.story_points) FILTER (t.status = 'Done') AS story_points_done,
       AVG(t.completed_date - t.started_date) FILTER (t.status = 'Done') AS avg_cycle_days
FROM clean.fact_task t
JOIN wh.dim_team tm USING (team_id)
JOIN wh.dim_sprint s USING (sprint_id)
GROUP BY ALL;

-- M22 Task completion rate = done / planned (cancelled excluded) x 100
CREATE OR REPLACE VIEW metrics.m22_task_completion_rate AS
SELECT team_id, team_name, sprint_id, sprint_name, sprint_end_date, planned_tasks, done_tasks,
       ROUND(100.0 * done_tasks / NULLIF(planned_tasks, 0), 2) AS task_completion_rate_pct,
       planned_tasks AS group_size, g.min_group_size
FROM clean.task_team_sprint
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M22') g
WHERE planned_tasks >= g.min_group_size;

-- M23 On-time delivery rate = done on or before sprint end / done x 100
CREATE OR REPLACE VIEW metrics.m23_on_time_delivery_rate AS
SELECT team_id, team_name, sprint_id, sprint_name, sprint_end_date, done_tasks, on_time_tasks,
       ROUND(100.0 * on_time_tasks / NULLIF(done_tasks, 0), 2) AS on_time_rate_pct,
       done_tasks AS group_size, g.min_group_size
FROM clean.task_team_sprint
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M23') g
WHERE done_tasks >= g.min_group_size;

-- M24 Velocity = story points completed in the sprint (do not compare across teams)
CREATE OR REPLACE VIEW metrics.m24_velocity AS
SELECT team_id, team_name, sprint_id, sprint_name, sprint_end_date, COALESCE(story_points_done, 0) AS velocity_points
FROM clean.task_team_sprint;

-- M25 Average cycle time = days from start to completion of done tasks
CREATE OR REPLACE VIEW metrics.m25_avg_cycle_time AS
SELECT team_id, team_name, sprint_id, sprint_name, sprint_end_date, ROUND(avg_cycle_days, 2) AS avg_cycle_time_days,
       done_tasks AS group_size, g.min_group_size
FROM clean.task_team_sprint
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M25') g
WHERE done_tasks >= g.min_group_size;


-- =====================================================================================
-- AI SIGNALS (M26 - M28)
-- =====================================================================================

-- M26 Anomaly flag rate by source and month (flags are leads, not proof)
CREATE OR REPLACE VIEW metrics.m26_anomaly_flag_rate AS
SELECT source_dataset, date_trunc('month', period)::DATE AS month, COUNT(*) AS scored_records,
       COUNT(*) FILTER (flagged = 'Y') AS flagged_records,
       ROUND(100.0 * COUNT(*) FILTER (flagged = 'Y') / COUNT(*), 2) AS flag_rate_pct
FROM clean.fact_anomaly GROUP BY 1, 2;

-- M27 High-risk share by department (never rank named people). Department via employee_key.
CREATE OR REPLACE VIEW metrics.m27_high_risk_share AS
SELECT r.as_of_date, e.department_id, d.department_name, COUNT(*) AS employees_scored,
       ROUND(100.0 * COUNT(*) FILTER (r.risk_band = 'High') / COUNT(*), 2) AS high_risk_share_pct,
       COUNT(*) AS group_size, MAX(g.min_group_size) AS min_group_size
FROM clean.fact_attrition_risk r
JOIN wh.dim_employee e ON e.employee_key = r.employee_key
JOIN wh.dim_department d ON d.department_id = e.department_id
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M27') g
GROUP BY ALL HAVING COUNT(*) >= MAX(g.min_group_size);

-- M28 Forecast error (MAPE): headcount forecast vs actual headcount_end.
--     Actuals exist only up to the cut-off, so error is empty until the forecast months happen.
CREATE OR REPLACE VIEW metrics.m28_forecast_mape AS
WITH actual AS (
    SELECT month_start_date AS month, department_id, headcount_end FROM wh.fact_headcount_monthly
    UNION ALL
    SELECT month_start_date, 'ALL', SUM(headcount_end) FROM wh.fact_headcount_monthly GROUP BY 1)
SELECT f.department_id, f.forecast_month, f.forecast_value, a.headcount_end AS actual_value,
       ROUND(100.0 * ABS(a.headcount_end - f.forecast_value) / NULLIF(a.headcount_end, 0), 2) AS abs_pct_error,
       CASE WHEN a.headcount_end IS NULL THEN 'waiting for actuals' ELSE 'measured' END AS status
FROM wh.fact_forecast f
LEFT JOIN actual a ON a.month = f.forecast_month AND a.department_id = f.department_id
WHERE f.metric = 'headcount_end';


-- =====================================================================================
-- METRIC CATALOG: every metric, its definition, source, owner and the view that implements it
-- =====================================================================================
CREATE OR REPLACE VIEW metrics.metric_catalog AS
WITH impl(metric_id, view_name) AS (VALUES
    ('M01', 'm01_headcount'), ('M02', 'm02_hires'), ('M03', 'm03_exits'),
    ('M04', 'm04_attrition_rate_monthly'), ('M05', 'm05_attrition_rate_rolling_12m'),
    ('M06', 'm06_voluntary_attrition_rate'), ('M07', 'm07_gross_pay'), ('M08', 'm08_net_pay'),
    ('M09', 'm09_payroll_cost'), ('M10', 'm10_cost_per_head'), ('M11', 'm11_overtime_share'),
    ('M12', 'm12_variable_pay_share'), ('M13', 'm13_attendance_rate'), ('M14', 'm14_late_arrival_rate'),
    ('M15', 'm15_lop_days'), ('M16', 'm16_revenue'), ('M17', 'm17_net_profit'),
    ('M18', 'm18_operating_margin'), ('M19', 'm19_payroll_pct_of_revenue'), ('M20', 'm20_dso'),
    ('M21', 'm21_overdue_receivables'), ('M22', 'm22_task_completion_rate'),
    ('M23', 'm23_on_time_delivery_rate'), ('M24', 'm24_velocity'), ('M25', 'm25_avg_cycle_time'),
    ('M26', 'm26_anomaly_flag_rate'), ('M27', 'm27_high_risk_share'), ('M28', 'm28_forecast_mape'))
SELECT d.metric_id, d.metric_name, 'metrics.' || i.view_name AS view_name, d.business_definition, d.formula,
       d.source_table, d.grain, d.unit, d.owner_team AS owner, g.min_group_size,
       d.good_direction, d.caveat,   -- added in Task 19 for the API
       EXISTS (SELECT 1 FROM information_schema.tables t
               WHERE t.table_schema = 'metrics' AND t.table_name = i.view_name) AS view_exists
FROM raw.metric_dictionary d
LEFT JOIN impl i USING (metric_id)
LEFT JOIN metrics.metric_min_group g USING (metric_id)
ORDER BY d.metric_id;
