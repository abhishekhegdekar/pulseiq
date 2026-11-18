-- =====================================================================================
-- Task 13 (PQ-13) - Cross-department impact view
--
-- GRAIN: one row per department and month. No other grain is allowed in this file.
--
-- JOIN ORDER (aggregate first, then join)
--   1. fact_headcount_monthly is the spine: it already has exactly one row per department and month,
--      including months where a department has no tasks.
--   2. payroll, attendance, leave and tasks are each summed to department x month ON THEIR OWN.
--   3. Each is LEFT JOINed to the spine on (month, department_id). A LEFT JOIN onto a unique key can
--      never add rows, so no amount can be counted twice. tests/test_phase3.py checks this after the join.
--   Joining the raw facts together first would repeat every payslip once per task, and inflate cost.
--
-- DEPARTMENT comes from the employee version (employee_key), the same rule as M09 and M13.
-- TASKS belong to the month their sprint STARTS, the rule the PQ-13 reference uses (tested against the end month,
--   due date, created date and completed date: only the start month matches). Cancelled tasks are not planned.
--   The 20 quarantined tasks stay out; the reference still counts them, see docs/department_reconciliation.md.
-- LEAVE is approved working days, from clean.t06_leave_day.
-- =====================================================================================

CREATE OR REPLACE VIEW clean.t13_task_dept_month AS
SELECT date_trunc('month', s.start_date)::DATE AS month, tm.department_id,
       COUNT(*) FILTER (t.status <> 'Cancelled') AS tasks,
       COUNT(*) FILTER (t.status = 'Done') AS tasks_done,
       SUM(t.story_points) FILTER (t.status = 'Done') AS story_points_done
FROM clean.fact_task t
JOIN wh.dim_team tm USING (team_id)
JOIN wh.dim_sprint s USING (sprint_id)
GROUP BY 1, 2;

CREATE OR REPLACE VIEW clean.t13_leave_dept_month AS
SELECT month, department_id, COUNT(*) AS leave_days
FROM clean.t06_leave_day WHERE status = 'Approved'
GROUP BY 1, 2;

CREATE OR REPLACE VIEW clean.t13_dept_month AS
SELECT h.month_start_date AS month, h.department_id,
       h.headcount_start, h.headcount_end, h.hires, h.exits,
       p.employees_paid, p.gross_pay, p.employer_cost, p.overtime_pay,
       a.scheduled_days, a.present_days, a.half_days_unpaid, a.late_arrivals, a.overtime_hours,
       l.leave_days, t.tasks, t.tasks_done, t.story_points_done
FROM wh.fact_headcount_monthly h
LEFT JOIN clean.t09_payroll_dept_month   p ON p.month = h.month_start_date AND p.department_id = h.department_id
LEFT JOIN clean.t06_attendance_dept_month a ON a.month = h.month_start_date AND a.department_id = h.department_id
LEFT JOIN clean.t13_leave_dept_month     l ON l.month = h.month_start_date AND l.department_id = h.department_id
LEFT JOIN clean.t13_task_dept_month      t ON t.month = h.month_start_date AND t.department_id = h.department_id
WHERE h.month_start_date BETWEEN (SELECT MIN(month) FROM clean.t09_payroll_dept_month)
                             AND (SELECT MAX(month) FROM clean.t09_payroll_dept_month);

-- What the app may read. Under 5 people paid the row is hidden (one person's pay);
-- attrition under the M04 minimum of 10 people is blanked, the rest of the row stays.
CREATE OR REPLACE VIEW metrics.t13_dept_month AS
SELECT x.month, x.department_id, d.department_name, x.headcount_start, x.headcount_end, x.hires,
       CASE WHEN x.headcount_start >= a.min_group_size THEN x.exits END AS exits,
       CASE WHEN x.headcount_start >= a.min_group_size
            THEN ROUND(100.0 * x.exits / NULLIF(x.headcount_start, 0), 2) END AS attrition_rate_pct,
       x.employees_paid, ROUND(x.employer_cost, 2) AS employer_cost, ROUND(x.overtime_pay, 2) AS overtime_cost,
       ROUND(ROUND(x.employer_cost, 2) / NULLIF(x.employees_paid, 0), 2) AS cost_per_head,
       ROUND(100.0 * x.overtime_pay / NULLIF(x.employer_cost, 0), 2) AS overtime_share_pct,
       x.overtime_hours, COALESCE(x.leave_days, 0) AS leave_days,
       ROUND(COALESCE(x.leave_days, 0) * 1.0 / NULLIF(x.headcount_end, 0), 2) AS leave_days_per_head,
       ROUND((x.present_days + 0.5 * x.half_days_unpaid) / NULLIF(x.scheduled_days, 0), 4) AS attendance_rate,
       x.tasks, x.tasks_done,
       ROUND(100.0 * x.tasks_done / NULLIF(x.tasks, 0), 2) AS task_completion_rate_pct,
       x.employees_paid AS group_size, g.min_group_size
FROM clean.t13_dept_month x
JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M09') g
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M04') a
WHERE x.employees_paid >= g.min_group_size;
