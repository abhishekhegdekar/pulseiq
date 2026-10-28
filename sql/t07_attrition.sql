-- =====================================================================================
-- Task 7 (PQ-07) - Attrition analytics: who leaves, when, after how long - and predicted risk
--
-- ACTUAL exits come from fact_headcount_monthly (the same source as M03 / M04 / M05), so the
-- numbers match the governed metrics. Tenure and exit type come from dim_employee.
-- PREDICTED risk comes from fact_attrition_risk (an AI feed). It is shown only by GROUP.
--
-- Privacy rules
--   * exits by department x month: department must have >= 10 people at the start of the month (M04)
--   * tenure / exit type by department: >= 5 leavers in the 12-month window, otherwise hidden
--   * risk by any group: >= 10 people scored (M27). Never a name, never an employee id.
-- =====================================================================================

-- -------------------------------------------------------------------------------------
-- One row per leaver (internal, clean schema only - the app cannot read it)
--   department = the version of the person valid on the exit date (their last department)
--   exit type  = Resigned -> Voluntary; Terminated -> Involuntary; Contract Ended -> Contract ended
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.t07_leaver AS
SELECT employee_id, department_id, job_level, hire_date, exit_date,
       date_trunc('month', exit_date)::DATE AS exit_month,
       datediff('month', hire_date, exit_date) AS tenure_months,
       CASE WHEN datediff('month', hire_date, exit_date) < 6  THEN '1. Under 6 months'
            WHEN datediff('month', hire_date, exit_date) < 12 THEN '2. 6-12 months'
            WHEN datediff('month', hire_date, exit_date) < 24 THEN '3. 1-2 years'
            WHEN datediff('month', hire_date, exit_date) < 60 THEN '4. 2-5 years'
            ELSE '5. 5 years +' END AS tenure_band,
       CASE employment_status WHEN 'Resigned' THEN 'Voluntary' WHEN 'Terminated' THEN 'Involuntary'
                              ELSE 'Contract ended' END AS exit_type
FROM (SELECT *, row_number() OVER (PARTITION BY employee_id ORDER BY valid_from DESC, employee_key DESC) AS rn
      FROM wh.dim_employee WHERE exit_date IS NOT NULL)
WHERE rn = 1;

-- -------------------------------------------------------------------------------------
-- Exits per department and month (M03 / M04 numbers + voluntary split)
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW metrics.t07_exits_dept_month AS
SELECT h.month_start_date AS month, h.department_id, d.department_name,
       h.headcount_start, h.headcount_end, h.exits, h.voluntary_exits, h.exits - h.voluntary_exits AS other_exits,
       ROUND(100.0 * h.exits / NULLIF(h.headcount_start, 0), 2) AS attrition_rate_pct,          -- M04
       h.headcount_start AS group_size, g.min_group_size
FROM wh.fact_headcount_monthly h
JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M04') g
WHERE h.headcount_start >= g.min_group_size;

CREATE OR REPLACE VIEW metrics.t07_exits_company_month AS
SELECT month_start_date AS month, SUM(headcount_start) AS headcount_start, SUM(headcount_end) AS headcount_end,
       SUM(exits) AS exits, SUM(voluntary_exits) AS voluntary_exits, SUM(exits) - SUM(voluntary_exits) AS other_exits,
       ROUND(100.0 * SUM(exits) / NULLIF(SUM(headcount_start), 0), 2) AS attrition_rate_pct
FROM wh.fact_headcount_monthly GROUP BY 1;

-- Rolling 12 months per department (M05 / M06 definitions) - the headline rate per department
CREATE OR REPLACE VIEW metrics.t07_attrition_12m_dept AS
SELECT a.month, a.department_id, a.department_name, a.exits_12m, v.voluntary_exits_12m, a.avg_headcount_12m,
       a.attrition_rate_12m_pct, v.voluntary_attrition_12m_pct, a.group_size, GREATEST(a.min_group_size, 10) AS min_group_size
FROM metrics.m05_attrition_rate_rolling_12m a
JOIN metrics.m06_voluntary_attrition_rate v USING (month, department_id);

-- -------------------------------------------------------------------------------------
-- Tenure at exit
--   company level per month (the company is never a small group, and no department is attached)
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW metrics.t07_exits_by_tenure_company AS
SELECT exit_month AS month, tenure_band, exit_type, COUNT(*) AS exits, SUM(tenure_months) AS tenure_months_total
FROM clean.t07_leaver
WHERE exit_month <= (SELECT MAX(month_start_date) FROM wh.fact_headcount_monthly)
GROUP BY ALL;

--   per department over the 12 months ending in each month, only when >= 5 people left
CREATE OR REPLACE VIEW metrics.t07_tenure_at_exit_dept_12m AS
WITH m AS (SELECT DISTINCT month_start_date AS month FROM wh.fact_headcount_monthly),
w AS (SELECT m.month, l.department_id,
             COUNT(*) AS leavers_12m,
             COUNT(*) FILTER (l.tenure_months < 12) AS left_within_1y,
             COUNT(*) FILTER (l.tenure_months < 24) AS left_within_2y,
             COUNT(*) FILTER (l.exit_type = 'Voluntary') AS voluntary,
             MEDIAN(l.tenure_months) AS median_tenure_months
      FROM m JOIN clean.t07_leaver l
        ON l.exit_month > m.month - INTERVAL 12 MONTH AND l.exit_month <= m.month
      GROUP BY ALL)
SELECT w.month, w.department_id, d.department_name, w.leavers_12m, w.left_within_1y, w.left_within_2y, w.voluntary,
       w.median_tenure_months, w.leavers_12m AS group_size, 5 AS min_group_size
FROM w JOIN wh.dim_department d USING (department_id)
WHERE w.leavers_12m >= 5;

-- -------------------------------------------------------------------------------------
-- PREDICTED risk (fact_attrition_risk, stale rows already removed by DQ-C11)
--   department via employee_key, like every other metric
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.t07_risk AS
SELECT r.prediction_id, r.as_of_date, r.risk_score_12m, r.risk_band, r.model_version, r.model_note,
       e.department_id, e.job_level, e.work_mode,
       CASE WHEN datediff('month', e.hire_date, r.as_of_date) < 12 THEN '1. Under 1 year'
            WHEN datediff('month', e.hire_date, r.as_of_date) < 36 THEN '2. 1-3 years'
            WHEN datediff('month', e.hire_date, r.as_of_date) < 72 THEN '3. 3-6 years'
            ELSE '4. 6 years +' END AS tenure_band,
       [r.top_reason_1, r.top_reason_2, r.top_reason_3] AS reasons
FROM clean.fact_attrition_risk r
JOIN wh.dim_employee e ON e.employee_key = r.employee_key;

-- Company summary (one row per scoring date)
CREATE OR REPLACE VIEW metrics.t07_risk_company AS
SELECT as_of_date, ANY_VALUE(model_version) AS model_version, ANY_VALUE(model_note) AS model_note,
       COUNT(*) AS employees_scored,
       COUNT(*) FILTER (risk_band = 'High') AS high, COUNT(*) FILTER (risk_band = 'Medium') AS medium,
       COUNT(*) FILTER (risk_band = 'Low') AS low,
       ROUND(AVG(risk_score_12m), 4) AS avg_risk_score,
       ROUND(SUM(risk_score_12m), 1) AS expected_leavers_12m,
       (SELECT COUNT(*) FROM wh.fact_attrition_risk) - COUNT(*) AS stale_rows_excluded
FROM clean.t07_risk GROUP BY 1;

-- By group: department, job level, tenure band, work mode. Groups under 10 people are hidden (M27).
CREATE OR REPLACE VIEW metrics.t07_risk_by_group AS
WITH g AS (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M27'),
x AS (
    SELECT 'Department' AS group_type, d.department_name AS group_value, r.*
    FROM clean.t07_risk r JOIN wh.dim_department d USING (department_id)
    UNION ALL SELECT 'Job level', 'Level ' || job_level, r.* FROM clean.t07_risk r
    UNION ALL SELECT 'Tenure', tenure_band, r.* FROM clean.t07_risk r
    UNION ALL SELECT 'Work mode', work_mode, r.* FROM clean.t07_risk r)
SELECT x.as_of_date, x.group_type, x.group_value, COUNT(*) AS employees_scored,
       COUNT(*) FILTER (risk_band = 'High') AS high, COUNT(*) FILTER (risk_band = 'Medium') AS medium,
       ROUND(100.0 * COUNT(*) FILTER (risk_band = 'High') / COUNT(*), 2) AS high_risk_share_pct,        -- M27
       ROUND(100.0 * COUNT(*) FILTER (risk_band IN ('High', 'Medium')) / COUNT(*), 2) AS high_or_medium_share_pct,
       ROUND(AVG(risk_score_12m), 4) AS avg_risk_score,
       ROUND(SUM(risk_score_12m), 1) AS expected_leavers_12m,
       COUNT(*) AS group_size, MAX(g.min_group_size) AS min_group_size
FROM x CROSS JOIN g
GROUP BY x.as_of_date, x.group_type, x.group_value
HAVING COUNT(*) >= MAX(g.min_group_size);

-- Why: the model's reasons, grouped into themes, counted over people in the High and Medium bands
CREATE OR REPLACE VIEW metrics.t07_risk_reason_themes AS
WITH r AS (SELECT as_of_date, risk_band, unnest(reasons) AS reason FROM clean.t07_risk
           WHERE risk_band IN ('High', 'Medium')),
t AS (SELECT as_of_date, risk_band,
             CASE WHEN regexp_matches(reason, '(?i)engagement|manager change|performance rating') THEN 'Engagement and manager'
                  WHEN regexp_matches(reason, '(?i)pay is|raise|job level') THEN 'Pay and growth'
                  WHEN regexp_matches(reason, '(?i)tenure|experience|previous employers') THEN 'Career stage (tenure, experience)'
                  WHEN regexp_matches(reason, '(?i)^department') THEN 'Department history'
                  ELSE 'Workload and work pattern' END AS theme
      FROM r)
SELECT as_of_date, theme,
       COUNT(*) FILTER (risk_band = 'High') AS mentions_high,
       COUNT(*) FILTER (risk_band = 'Medium') AS mentions_medium,
       COUNT(*) AS mentions,
       (SELECT COUNT(*) FROM clean.t07_risk WHERE risk_band IN ('High', 'Medium')) AS group_size,
       10 AS min_group_size
FROM t GROUP BY 1, 2;
