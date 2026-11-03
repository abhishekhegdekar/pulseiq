-- =====================================================================================
-- Task 15 (PQ-15) - Executive company-health scorecard: 8 KPIs, company level, per month
--
-- Every value is read from a metric view. Nothing is calculated from a fact table here, so a number can always
-- be traced to the view named in source_view, and every KPI is a metric from metric_dictionary.
--
-- TARGETS follow the official tables only
--   Attendance, overtime, attrition, task completion -> kpi_targets. It sets targets per department, so the
--     company target is the plain average, except overtime (0.5% or 3.0% depending on the department), which is
--     weighted by each department's employer cost, because the company figure is a cost-weighted average too.
--   Payroll cost -> budget_payroll_dept_month.
--   Revenue, margin and DSO have NO official target, so they show 'No target'. A colour is never invented.
-- STATUS uses the same written tolerances as Task 10 (metrics.t10_status_rules).
-- TREND compares with the previous month. 'Better' or 'Worse' respects the KPI's good direction.
-- =====================================================================================

CREATE OR REPLACE VIEW metrics.t15_task_completion_company AS
SELECT date_trunc('month', sprint_end_date)::DATE AS month, SUM(planned_tasks) AS planned_tasks, SUM(done_tasks) AS done_tasks,
       ROUND(100.0 * SUM(done_tasks) / NULLIF(SUM(planned_tasks), 0), 2) AS task_completion_rate_pct
FROM metrics.m22_task_completion_rate GROUP BY 1;

CREATE OR REPLACE VIEW metrics.t15_company_targets AS
SELECT k.month, AVG(k.attendance_rate_target) * 100 AS attendance_target, AVG(k.attrition_monthly_target_pct) AS attrition_target,
       AVG(k.task_completion_target_pct) AS task_target,
       SUM(k.overtime_share_target_pct * c.employer_cost) / SUM(c.employer_cost) AS overtime_target
FROM wh.kpi_targets k
LEFT JOIN metrics.m09_payroll_cost c USING (month, department_id)
GROUP BY 1;

CREATE OR REPLACE VIEW metrics.t15_scorecard AS
WITH k AS (
    SELECT 1 AS kpi_order, 'Revenue' AS kpi, 'M16' AS metric_id, 'metrics.m16_revenue' AS source_view, 'pnl' AS page, 'inr' AS unit,
           'higher' AS better, month, revenue::DOUBLE AS value, NULL::DOUBLE AS target, NULL::DOUBLE AS amber_band
    FROM metrics.m16_revenue
    UNION ALL
    SELECT 2, 'Operating margin', 'M18', 'metrics.m18_operating_margin', 'pnl', 'pct', 'higher', month, operating_margin_pct, NULL, NULL
    FROM metrics.m18_operating_margin
    UNION ALL
    SELECT 3, 'Days sales outstanding', 'M20', 'metrics.m20_dso', 'cash', 'days', 'lower', month, dso_days, NULL, NULL
    FROM metrics.m20_dso
    UNION ALL
    SELECT 4, 'Payroll cost vs budget', 'M09', 'metrics.t10_budget_vs_actual_company', 'budget', 'inr', 'lower', month, actual, budget, budget * 0.02
    FROM metrics.t10_budget_vs_actual_company
    UNION ALL
    SELECT 5, 'Attendance rate', 'M13', 'metrics.t06_attendance_company_month', 'attendance', 'pct', 'higher', a.month, 100.0 * a.attendance_rate, t.attendance_target, 2.0
    FROM metrics.t06_attendance_company_month a JOIN metrics.t15_company_targets t USING (month)
    UNION ALL
    SELECT 6, 'Overtime share', 'M11', 'metrics.t09_payroll_company_month', 'payroll', 'pct', 'lower', p.month,
           ROUND(100.0 * p.overtime_pay / NULLIF(p.employer_cost, 0), 2), t.overtime_target, t.overtime_target * 0.5
    FROM metrics.t09_payroll_company_month p JOIN metrics.t15_company_targets t USING (month)
    UNION ALL
    SELECT 7, 'Monthly attrition', 'M04', 'metrics.m04_attrition_rate_monthly_company', 'attrition', 'pct', 'lower', r.month, r.attrition_rate_pct, t.attrition_target, t.attrition_target
    FROM metrics.m04_attrition_rate_monthly_company r JOIN metrics.t15_company_targets t USING (month)
    UNION ALL
    SELECT 8, 'Task completion', 'M22', 'metrics.t15_task_completion_company', 'teams', 'pct', 'higher', c.month, c.task_completion_rate_pct, t.task_target, 5.0
    FROM metrics.t15_task_completion_company c JOIN metrics.t15_company_targets t USING (month)),
w AS (SELECT *, LAG(value) OVER (PARTITION BY kpi_order ORDER BY month) AS previous_value FROM k
      WHERE month BETWEEN (SELECT MIN(month) FROM metrics.t10_budget_vs_actual_company)
                      AND (SELECT MAX(month) FROM metrics.t10_budget_vs_actual_company))
SELECT kpi_order, kpi, metric_id, source_view, page, unit, better, month, value, ROUND(target, 2) AS target, previous_value,
       CASE WHEN target IS NULL THEN 'No target'
            WHEN value IS NULL THEN 'No data'
            WHEN better = 'higher' AND value >= target THEN 'Green'
            WHEN better = 'higher' AND value >= target - amber_band THEN 'Amber'
            WHEN better = 'lower'  AND value <= target THEN 'Green'
            WHEN better = 'lower'  AND value <= target + amber_band THEN 'Amber'
            ELSE 'Red' END AS status,
       CASE WHEN previous_value IS NULL OR value IS NULL THEN 'No earlier month'
            WHEN value = previous_value THEN 'Flat'
            WHEN (value > previous_value) = (better = 'higher') THEN 'Better'
            ELSE 'Worse' END AS trend
FROM w;
