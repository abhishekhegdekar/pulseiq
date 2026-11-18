-- =====================================================================================
-- Task 10 (PQ-10) - Budget versus actual, and KPIs against targets
--
-- SIGN RULE (written on the page too)
--   variance   = actual - budget            positive = OVERSPEND (bad), negative = underspend
--   variance % = variance / budget x 100
-- Actual payroll = employer cost (M09) from the clean layer, i.e. after the 4 excluded rows (Task 9).
--
-- TRAFFIC LIGHTS
--   The TARGET values come from kpi_targets (department x month). kpi_targets gives targets, not bands,
--   so the amber tolerance below is my rule, the same for every department:
--     Payroll vs budget   Green <= budget        Amber over by up to 2%        Red over by more than 2%
--     Attendance (M13)    Green >= target        Amber up to 2 pts below       Red more than 2 pts below
--     Overtime share (M11)Green <= target        Amber up to 1.5x target       Red above 1.5x target
--     Attrition (M04)     Green <= target        Amber up to 2x target         Red above 2x target
--     Task completion(M22)Green >= target        Amber up to 5 pts below       Red more than 5 pts below
--   No target in kpi_targets -> 'No target'. Metric hidden by the minimum group size -> 'Hidden'.
-- =====================================================================================

CREATE OR REPLACE VIEW metrics.t10_status_rules AS
SELECT * FROM (VALUES
    (1, 'Payroll vs budget', 'lower is better', 'actual <= budget', 'over budget by up to 2%', 'over budget by more than 2%', 'budget_payroll_dept_month'),
    (2, 'Attendance rate', 'higher is better', 'rate >= target', 'up to 2 pts below target', 'more than 2 pts below target', 'kpi_targets.attendance_rate_target'),
    (3, 'Overtime share', 'lower is better', 'share <= target', 'up to 1.5x the target', 'above 1.5x the target', 'kpi_targets.overtime_share_target_pct'),
    (4, 'Monthly attrition', 'lower is better', 'rate <= target', 'up to 2x the target', 'above 2x the target', 'kpi_targets.attrition_monthly_target_pct'),
    (5, 'Task completion', 'higher is better', 'rate >= target', 'up to 5 pts below target', 'more than 5 pts below target', 'kpi_targets.task_completion_target_pct')
) AS t(sort_order, kpi, direction, green, amber, red, target_source);

-- -------------------------------------------------------------------------------------
-- Budget vs actual per department and month (departments under 5 people hidden: one person's pay)
-- -------------------------------------------------------------------------------------
-- Task 16 change: payroll is joined FULL, not LEFT. Before, a department that is paid but has no budget row yet
-- (a new department in its first month) vanished from this table AND from the company total, so payroll looked
-- smaller than it was. Now it stays in, with budget NULL and status 'No budget'. Only months that HAVE a budget
-- are kept, so the months shown here do not change.
CREATE OR REPLACE VIEW clean.t10_budget_actual AS
SELECT COALESCE(b.month, p.month) AS month, COALESCE(b.department_id, p.department_id) AS department_id,
       b.budget_payroll_cost AS budget,
       COALESCE(p.employer_cost, 0) AS actual, COALESCE(p.employees_paid, 0) AS employees_paid,
       COALESCE(p.variable_pay, 0) AS variable_pay
FROM wh.budget_payroll_dept_month b
FULL JOIN clean.t09_payroll_dept_month p USING (month, department_id)
WHERE COALESCE(b.month, p.month) IN (SELECT DISTINCT month FROM wh.budget_payroll_dept_month);

CREATE OR REPLACE VIEW metrics.t10_budget_vs_actual AS
SELECT x.month, x.department_id, d.department_name, x.budget, ROUND(x.actual, 2) AS actual,
       ROUND(x.actual - x.budget, 2) AS variance,                                   -- + = overspend
       ROUND(100.0 * (x.actual - x.budget) / NULLIF(x.budget, 0), 2) AS variance_pct,
       CASE WHEN x.budget IS NULL THEN 'No budget'
            WHEN x.actual <= x.budget THEN 'Green'
            WHEN x.actual <= x.budget * 1.02 THEN 'Amber' ELSE 'Red' END AS status,
       x.employees_paid, ROUND(x.variable_pay, 2) AS variable_pay,
       x.employees_paid AS group_size, g.min_group_size
FROM clean.t10_budget_actual x
JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M09') g
WHERE x.employees_paid >= g.min_group_size;

CREATE OR REPLACE VIEW metrics.t10_budget_vs_actual_company AS
SELECT month, SUM(budget) AS budget, ROUND(SUM(actual), 2) AS actual,
       ROUND(SUM(actual) - SUM(budget), 2) AS variance,
       ROUND(100.0 * (SUM(actual) - SUM(budget)) / SUM(budget), 2) AS variance_pct,
       CASE WHEN SUM(actual) <= SUM(budget) THEN 'Green'
            WHEN SUM(actual) <= SUM(budget) * 1.02 THEN 'Amber' ELSE 'Red' END AS status
FROM clean.t10_budget_actual GROUP BY 1;

-- -------------------------------------------------------------------------------------
-- KPI actuals vs targets, one row per department x month x KPI
--   Task completion per department-month = done / planned of the department's teams, for sprints
--   that END in that month (M22 rule, cancelled excluded)
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.t10_task_dept_month AS
SELECT date_trunc('month', s.end_date)::DATE AS month, tm.department_id,
       COUNT(*) FILTER (t.status <> 'Cancelled') AS planned_tasks, COUNT(*) FILTER (t.status = 'Done') AS done_tasks
FROM clean.fact_task t JOIN wh.dim_team tm USING (team_id) JOIN wh.dim_sprint s USING (sprint_id)
GROUP BY 1, 2;

CREATE OR REPLACE VIEW metrics.t10_kpi_status AS
WITH k AS (
    SELECT k.month, k.department_id, 2 AS sort_order, 'Attendance rate' AS kpi,
           100.0 * a.attendance_rate AS actual, 100.0 * k.attendance_rate_target AS target, 'higher' AS better,
           2.0 AS amber_band, a.month IS NULL AS hidden
    FROM wh.kpi_targets k LEFT JOIN metrics.m13_attendance_rate a USING (month, department_id)
    UNION ALL
    SELECT k.month, k.department_id, 3, 'Overtime share', o.overtime_share_pct, k.overtime_share_target_pct, 'lower',
           k.overtime_share_target_pct * 0.5, o.month IS NULL
    FROM wh.kpi_targets k LEFT JOIN metrics.m11_overtime_share o USING (month, department_id)
    UNION ALL
    SELECT k.month, k.department_id, 4, 'Monthly attrition', r.attrition_rate_pct, k.attrition_monthly_target_pct, 'lower',
           k.attrition_monthly_target_pct, r.month IS NULL
    FROM wh.kpi_targets k LEFT JOIN metrics.m04_attrition_rate_monthly r USING (month, department_id)
    UNION ALL
    SELECT k.month, k.department_id, 5, 'Task completion',
           100.0 * t.done_tasks / NULLIF(t.planned_tasks, 0), k.task_completion_target_pct, 'higher',
           5.0, t.planned_tasks IS NULL OR t.planned_tasks < 5
    FROM wh.kpi_targets k LEFT JOIN clean.t10_task_dept_month t USING (month, department_id))
SELECT k.month, k.department_id, d.department_name, k.sort_order, k.kpi,
       ROUND(k.actual, 2) AS actual, ROUND(k.target, 2) AS target, k.better,
       ROUND(CASE WHEN k.better = 'higher' THEN k.actual - k.target ELSE k.target - k.actual END, 2) AS gap_good_positive,
       CASE WHEN k.target IS NULL THEN 'No target'
            WHEN k.hidden OR k.actual IS NULL THEN 'Hidden'
            WHEN k.better = 'higher' AND k.actual >= k.target THEN 'Green'
            WHEN k.better = 'higher' AND k.actual >= k.target - k.amber_band THEN 'Amber'
            WHEN k.better = 'lower'  AND k.actual <= k.target THEN 'Green'
            WHEN k.better = 'lower'  AND k.actual <= k.target + k.amber_band THEN 'Amber'
            ELSE 'Red' END AS status
FROM k JOIN wh.dim_department d USING (department_id);
