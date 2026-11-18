-- =====================================================================================
-- Task 18 (PQ-18) - Self-service KPI explorer: company -> department -> team, privacy built in
--
-- ONE long table, metrics.t18_explorer: month x level x group x metric. The explorer page, the role rules and the
-- privacy tests all read it. Values that must not be seen are NULL IN THE DATA, not just hidden on the screen,
-- so no page, export or API can show them by mistake.
--
-- TEAMS. A person belongs to the delivery team they work tasks for (fact_task.assignee_employee_id; every person
--   works for exactly one team). People with no tasks (mostly department heads) form a group "Not in a delivery
--   team" inside their department, so team groups always add up to the department.
--
-- SAME NUMBERS AS THE GOVERNED VIEWS. Company and department values use the exact definitions of
--   M01 (metrics.m01_headcount), M03 (m03_exits), M05 (m05_attrition_rate_rolling_12m), M09 / M10 / M11
--   (t09_payroll_dept_month), M13 (t06_attendance_dept_month) and M22 / M23 (m22 / m23 by team and sprint).
--   tests/test_privacy.py checks every department-month against those views.
--
-- PRIVACY, three rules, applied in this order
--   1. PRIMARY:   a group smaller than the metric's minimum group size (metric_dictionary) is hidden.
--   2. PARENT:    if a department is hidden, all of its teams are hidden.
--   3. SECONDARY: if exactly ONE group under a parent is hidden, its value could be worked out as
--                 parent minus the visible groups. So the next-smallest group is hidden as well
--                 ("complementary suppression"). Smallest = smallest average size over the whole period, so the
--                 same group is chosen every month and in every metric (no month-to-month differencing).
--   Hidden rows keep NO value and NO exact group size; the status says why they are hidden.
-- =====================================================================================

-- -------------------------------------------------------------------------------------
-- Team membership and the group list
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.t18_employee_team AS
SELECT assignee_employee_id AS employee_id, MIN(team_id) AS team_id
FROM wh.fact_task WHERE assignee_employee_id IS NOT NULL
GROUP BY 1;

CREATE OR REPLACE VIEW clean.t18_group AS
SELECT t.department_id, t.team_id AS team_key, t.team_name
FROM wh.dim_team t
UNION ALL
SELECT department_id, 'NT-' || department_id AS team_key, 'Not in a delivery team' AS team_name
FROM wh.dim_department;

-- -------------------------------------------------------------------------------------
-- Ingredients per month x department x team (all additive, so every level is a plain SUM)
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.t18_people AS
WITH member AS (
    SELECT e.month, e.employee_id, e.department_id,
           COALESCE(CASE WHEN tm.department_id = e.department_id THEN tm.team_id END, 'NT-' || e.department_id) AS team_key
    FROM clean.employee_month_end e
    LEFT JOIN clean.t18_employee_team et USING (employee_id)
    LEFT JOIN wh.dim_team tm ON tm.team_id = et.team_id),
leaver AS (
    SELECT l.exit_month AS month, l.employee_id, l.department_id,
           COALESCE(CASE WHEN tm.department_id = l.department_id THEN tm.team_id END, 'NT-' || l.department_id) AS team_key
    FROM clean.t07_leaver l
    LEFT JOIN clean.t18_employee_team et USING (employee_id)
    LEFT JOIN wh.dim_team tm ON tm.team_id = et.team_id)
SELECT month, department_id, team_key, SUM(headcount) AS headcount, SUM(exits) AS exits
FROM (SELECT month, department_id, team_key, 1 AS headcount, 0 AS exits FROM member
      UNION ALL
      SELECT month, department_id, team_key, 0, 1 FROM leaver)
GROUP BY ALL;

CREATE OR REPLACE VIEW clean.t18_pay AS
SELECT date_trunc('month', p.period_end_date)::DATE AS month, e.department_id,
       COALESCE(CASE WHEN tm.department_id = e.department_id THEN tm.team_id END, 'NT-' || e.department_id) AS team_key,
       p.employee_id, p.employer_cost, p.overtime_pay
FROM clean.fact_payroll p
JOIN wh.dim_employee e ON e.employee_key = p.employee_key
LEFT JOIN clean.t18_employee_team et ON et.employee_id = p.employee_id
LEFT JOIN wh.dim_team tm ON tm.team_id = et.team_id;

CREATE OR REPLACE VIEW clean.t18_attendance AS
SELECT date_trunc('month', a.period_end_date)::DATE AS month, e.department_id,
       COALESCE(CASE WHEN tm.department_id = e.department_id THEN tm.team_id END, 'NT-' || e.department_id) AS team_key,
       a.employee_id, a.present_days, a.half_days_unpaid, a.scheduled_days
FROM clean.fact_attendance_monthly a
JOIN wh.dim_employee e ON e.employee_key = a.employee_key
LEFT JOIN clean.t18_employee_team et ON et.employee_id = a.employee_id
LEFT JOIN wh.dim_team tm ON tm.team_id = et.team_id;

-- delivery: M22 / M23 ingredients by team and the month the sprint ends (same rule as t15_task_completion_company)
CREATE OR REPLACE VIEW clean.t18_delivery AS
SELECT date_trunc('month', s.sprint_end_date)::DATE AS month, tm.department_id, s.team_id AS team_key,
       s.planned_tasks, s.done_tasks, s.on_time_tasks
FROM clean.task_team_sprint s JOIN wh.dim_team tm USING (team_id);

-- -------------------------------------------------------------------------------------
-- Values at three levels. level 0 = company, 1 = department, 2 = team
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.t18_values AS
WITH months AS (SELECT DISTINCT month FROM clean.employee_month_end),
groups AS (   -- every month x every group, so a group with no data still exists (and is hidden, not missing)
    SELECT m.month, 0 AS level, 'ALL' AS department_id, 'ALL' AS team_key FROM months m
    UNION ALL SELECT m.month, 1, d.department_id, 'ALL' FROM months m CROSS JOIN wh.dim_department d
    UNION ALL SELECT m.month, 2, g.department_id, g.team_key FROM months m CROSS JOIN clean.t18_group g),
people AS (
    SELECT month, GROUPING(department_id) + GROUPING(team_key) AS g, department_id, team_key,
           SUM(headcount) AS headcount, SUM(exits) AS exits
    FROM clean.t18_people GROUP BY GROUPING SETS ((month), (month, department_id), (month, department_id, team_key))),
pay AS (
    SELECT month, GROUPING(department_id) + GROUPING(team_key) AS g, department_id, team_key,
           COUNT(DISTINCT employee_id) AS employees_paid, SUM(employer_cost) AS employer_cost, SUM(overtime_pay) AS overtime_pay
    FROM clean.t18_pay GROUP BY GROUPING SETS ((month), (month, department_id), (month, department_id, team_key))),
att AS (
    SELECT month, GROUPING(department_id) + GROUPING(team_key) AS g, department_id, team_key,
           COUNT(DISTINCT employee_id) AS employees, SUM(present_days) AS present_days,
           SUM(half_days_unpaid) AS half_days_unpaid, SUM(scheduled_days) AS scheduled_days
    FROM clean.t18_attendance GROUP BY GROUPING SETS ((month), (month, department_id), (month, department_id, team_key))),
dlv AS (
    SELECT month, GROUPING(department_id) + GROUPING(team_key) AS g, department_id, team_key,
           SUM(planned_tasks) AS planned_tasks, SUM(done_tasks) AS done_tasks, SUM(on_time_tasks) AS on_time_tasks
    FROM clean.t18_delivery GROUP BY GROUPING SETS ((month), (month, department_id), (month, department_id, team_key))),
j AS (
    SELECT gr.month, gr.level, gr.department_id, gr.team_key,
           COALESCE(p.headcount, 0) AS headcount, COALESCE(p.exits, 0) AS exits,
           COALESCE(y.employees_paid, 0) AS employees_paid, y.employer_cost, y.overtime_pay,
           COALESCE(a.employees, 0) AS att_employees, a.present_days, a.half_days_unpaid, a.scheduled_days,
           COALESCE(d.planned_tasks, 0) AS planned_tasks, COALESCE(d.done_tasks, 0) AS done_tasks, d.on_time_tasks
    FROM groups gr
    LEFT JOIN people p ON p.month = gr.month AND 2 - p.g = gr.level
         AND COALESCE(p.department_id, 'ALL') = gr.department_id AND COALESCE(p.team_key, 'ALL') = gr.team_key
    LEFT JOIN pay y ON y.month = gr.month AND 2 - y.g = gr.level
         AND COALESCE(y.department_id, 'ALL') = gr.department_id AND COALESCE(y.team_key, 'ALL') = gr.team_key
    LEFT JOIN att a ON a.month = gr.month AND 2 - a.g = gr.level
         AND COALESCE(a.department_id, 'ALL') = gr.department_id AND COALESCE(a.team_key, 'ALL') = gr.team_key
    LEFT JOIN dlv d ON d.month = gr.month AND 2 - d.g = gr.level
         AND COALESCE(d.department_id, 'ALL') = gr.department_id AND COALESCE(d.team_key, 'ALL') = gr.team_key),
w AS (   -- M05 needs 12 months of exits and month-end headcount for the same group
    SELECT *, SUM(exits) OVER win AS exits_12m, AVG(headcount) OVER win AS avg_headcount_12m, COUNT(*) OVER win AS months_12m
    FROM j WINDOW win AS (PARTITION BY level, department_id, team_key ORDER BY month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW))
SELECT * FROM w
WHERE month BETWEEN (SELECT first_report_month FROM metrics.t16_report_stamp)
                AND (SELECT last_report_month FROM metrics.t16_report_stamp);

-- -------------------------------------------------------------------------------------
-- The metrics the explorer allows, with the governed view each one matches
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW metrics.t18_explorer_metrics AS
SELECT x.*, d.metric_name, d.business_definition AS definition, d.formula, d.good_direction,
       COALESCE(TRY_CAST(regexp_extract(CAST(d.minimum_group_size AS VARCHAR), '\d+') AS INTEGER), 0) AS min_group_size
FROM (VALUES
    (1, 'M01', 'Headcount',                       'people',   'count', 'people',  'metrics.m01_headcount'),
    (2, 'M03', 'Exits',                           'people',   'count', 'people',  'metrics.m03_exits'),
    (3, 'M05', 'Attrition rate, rolling 12 months','people',  'pct',   'people',  'metrics.m05_attrition_rate_rolling_12m'),
    (4, 'M13', 'Attendance rate',                 'people',   'pct',   'people',  'metrics.t06_attendance_dept_month'),
    (5, 'M09', 'Payroll cost (employer cost)',    'pay',      'inr',   'people paid', 'metrics.t09_payroll_dept_month'),
    (6, 'M10', 'Cost per head',                   'pay',      'inr',   'people paid', 'metrics.t09_payroll_dept_month'),
    (7, 'M11', 'Overtime share of pay',           'pay',      'pct',   'people paid', 'metrics.m11_overtime_share'),
    (8, 'M22', 'Task completion rate',            'delivery', 'pct',   'tasks',   'metrics.m22_task_completion_rate'),
    (9, 'M23', 'On-time delivery rate',           'delivery', 'pct',   'done tasks', 'metrics.m23_on_time_delivery_rate')
) AS x(sort_order, metric_id, label, family, unit, group_unit, matches_view)
JOIN raw.metric_dictionary d USING (metric_id);

-- -------------------------------------------------------------------------------------
-- Long table with privacy applied
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.t18_long AS
SELECT v.month, v.level, v.department_id, v.team_key, m.metric_id, m.min_group_size,
       CASE m.metric_id
            WHEN 'M01' THEN v.headcount
            WHEN 'M03' THEN v.exits
            WHEN 'M05' THEN CASE WHEN v.months_12m = 12 THEN ROUND(100.0 * v.exits_12m / NULLIF(v.avg_headcount_12m, 0), 2) END
            WHEN 'M13' THEN ROUND(100.0 * (v.present_days + 0.5 * v.half_days_unpaid) / NULLIF(v.scheduled_days, 0), 2)
            WHEN 'M09' THEN ROUND(v.employer_cost, 2)
            WHEN 'M10' THEN ROUND(ROUND(v.employer_cost, 2) / NULLIF(v.employees_paid, 0), 2)
            WHEN 'M11' THEN ROUND(100.0 * v.overtime_pay / NULLIF(v.employer_cost, 0), 2)
            WHEN 'M22' THEN ROUND(100.0 * v.done_tasks / NULLIF(v.planned_tasks, 0), 2)
            WHEN 'M23' THEN ROUND(100.0 * v.on_time_tasks / NULLIF(v.done_tasks, 0), 2)
       END AS value,
       CASE m.metric_id   -- the group the minimum size is tested on (metric_dictionary grain)
            WHEN 'M01' THEN v.headcount WHEN 'M03' THEN v.headcount
            WHEN 'M05' THEN ROUND(v.avg_headcount_12m)
            WHEN 'M13' THEN v.att_employees
            WHEN 'M22' THEN v.planned_tasks WHEN 'M23' THEN v.done_tasks
            ELSE v.employees_paid END AS group_size
FROM clean.t18_values v CROSS JOIN metrics.t18_explorer_metrics m
-- delivery metrics only exist for delivery teams: "Not in a delivery team" has no tasks BY DEFINITION, so it is
-- left out (it is not a hidden group of people and must not make real teams hidden)
WHERE NOT (m.family = 'delivery' AND v.team_key LIKE 'NT-%');

CREATE OR REPLACE VIEW clean.t18_private AS
WITH r AS (   -- rule 1 + a stable size rank inside each parent (average size over the whole period)
    SELECT *, level > 0 AND COALESCE(group_size, 0) < GREATEST(min_group_size, 1) AS primary_hidden,
           CASE level WHEN 1 THEN 'ALL' WHEN 2 THEN department_id END AS parent,
           AVG(COALESCE(group_size, 0)) OVER (PARTITION BY metric_id, level, department_id, team_key) AS avg_size
    FROM clean.t18_long),
dept AS (     -- rule 3 at department level
    SELECT *, primary_hidden
              OR (SUM(primary_hidden::INT) OVER p = 1
                  AND NOT primary_hidden
                  AND avg_size = MIN(CASE WHEN NOT primary_hidden THEN avg_size END) OVER p) AS hidden,
           CASE WHEN primary_hidden THEN 'small' WHEN SUM(primary_hidden::INT) OVER p = 1 THEN 'secondary' END AS why
    FROM r WHERE level = 1
    WINDOW p AS (PARTITION BY metric_id, month)),
team0 AS (    -- rule 2: teams of a hidden department are hidden
    SELECT t.*, d.hidden AS parent_hidden
    FROM r t JOIN dept d ON d.metric_id = t.metric_id AND d.month = t.month AND d.department_id = t.department_id
    WHERE t.level = 2),
team AS (     -- rule 3 at team level
    SELECT *, parent_hidden OR primary_hidden
              OR (SUM(primary_hidden::INT) OVER p = 1
                  AND NOT primary_hidden
                  AND avg_size = MIN(CASE WHEN NOT primary_hidden THEN avg_size END) OVER p) AS hidden,
           CASE WHEN parent_hidden THEN 'parent' WHEN primary_hidden THEN 'small'
                WHEN SUM(primary_hidden::INT) OVER p = 1 THEN 'secondary' END AS why
    FROM team0
    WINDOW p AS (PARTITION BY metric_id, month, department_id))
SELECT month, level, department_id, team_key, metric_id, min_group_size, value, group_size, FALSE AS hidden, NULL AS why
FROM r WHERE level = 0
UNION ALL SELECT month, level, department_id, team_key, metric_id, min_group_size, value, group_size, hidden, why FROM dept
UNION ALL SELECT month, level, department_id, team_key, metric_id, min_group_size, value, group_size, hidden, why FROM team;

-- The one view the explorer, the role rules and the tests read
CREATE OR REPLACE VIEW metrics.t18_explorer AS
SELECT p.month,
       CASE p.level WHEN 0 THEN 'Company' WHEN 1 THEN 'Department' ELSE 'Team' END AS level, p.level AS level_order,
       p.department_id, COALESCE(d.department_name, 'Whole company') AS department_name,
       p.team_key, COALESCE(g.team_name, CASE p.level WHEN 0 THEN 'Whole company' ELSE 'All teams' END) AS team_name,
       p.metric_id,
       CASE WHEN p.hidden THEN NULL ELSE p.value END AS value,
       CASE WHEN p.hidden THEN NULL ELSE p.group_size END AS group_size,
       p.min_group_size,
       CASE WHEN NOT p.hidden AND p.value IS NULL THEN 'No data'
            WHEN NOT p.hidden THEN 'Shown'
            WHEN p.why = 'small' THEN 'Hidden: fewer than ' || p.min_group_size || ' in the group'
            WHEN p.why = 'parent' THEN 'Hidden: the department is hidden'
            ELSE 'Hidden: protects a smaller hidden group' END AS status
FROM clean.t18_private p
LEFT JOIN wh.dim_department d ON d.department_id = p.department_id
LEFT JOIN clean.t18_group g ON g.team_key = p.team_key AND p.level = 2;

-- -------------------------------------------------------------------------------------
-- Who may see what (05_Starter/demo_users.csv). The app applies this before it shows anything.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW metrics.t18_role_access AS
SELECT * FROM (VALUES
    ('EXECUTIVE', 'people',   'Company',    'all'),
    ('EXECUTIVE', 'pay',      'Company',    'all'),
    ('EXECUTIVE', 'delivery', 'Company',    'all'),
    ('HR',        'people',   'Company',    'all'),
    ('HR',        'people',   'Department', 'all'),
    ('HR',        'people',   'Team',       'all'),
    ('HR',        'pay',      'Company',    'all'),
    ('HR',        'pay',      'Department', 'all'),
    ('HR',        'pay',      'Team',       'own department'),
    ('HR',        'delivery', 'Company',    'all'),
    ('HR',        'delivery', 'Department', 'all'),
    ('MANAGER',   'people',   'Team',       'own team'),
    ('MANAGER',   'delivery', 'Team',       'own team'),
    ('ADMIN',     'people',   'Company',    'all'),
    ('ADMIN',     'people',   'Department', 'all'),
    ('ADMIN',     'people',   'Team',       'all'),
    ('ADMIN',     'pay',      'Company',    'all'),
    ('ADMIN',     'pay',      'Department', 'all'),
    ('ADMIN',     'pay',      'Team',       'all'),
    ('ADMIN',     'delivery', 'Company',    'all'),
    ('ADMIN',     'delivery', 'Department', 'all'),
    ('ADMIN',     'delivery', 'Team',       'all')
) AS t(role, family, level, scope);
