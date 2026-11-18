-- =====================================================================================
-- Task 9 (PQ-09) - Payroll cost by department and month, and reconciliation
--
-- Source: clean.fact_payroll = wh.fact_payroll minus the rows the quality gatekeeper excluded:
--   DQ-C03 duplicate payroll rows (same employee paid twice in one run)       2 rows
--   DQ-C04 payroll rows for employee ids that do not exist in dim_employee    2 rows
-- Department via employee_key (the department the person was in when the pay was earned).
-- Privacy: only totals and averages, never a single person's pay; groups under 5 people hidden (M07-M10).
-- =====================================================================================

CREATE OR REPLACE VIEW clean.t09_payroll_dept_month AS
SELECT date_trunc('month', p.period_end_date)::DATE AS month, e.department_id,
       COUNT(DISTINCT p.employee_id)                                  AS employees_paid,
       SUM(p.gross_pay)                                               AS gross_pay,
       SUM(p.net_pay)                                                 AS net_pay,
       SUM(p.employer_cost)                                           AS employer_cost,
       SUM(p.earned_fixed_pay)                                        AS fixed_pay,
       SUM(p.variable_pay)                                            AS variable_pay,
       SUM(p.overtime_pay)                                            AS overtime_pay,
       SUM(p.total_deductions)                                        AS employee_deductions,
       SUM(p.pf_employer + p.esi_employer)                            AS employer_contributions
FROM clean.fact_payroll p
JOIN wh.dim_employee e ON e.employee_key = p.employee_key
GROUP BY 1, 2;

CREATE OR REPLACE VIEW metrics.t09_payroll_dept_month AS
SELECT p.month, p.department_id, d.department_name, p.employees_paid,
       ROUND(p.gross_pay, 2) AS gross_pay, ROUND(p.net_pay, 2) AS net_pay, ROUND(p.employer_cost, 2) AS employer_cost,
       ROUND(p.fixed_pay, 2) AS fixed_pay, ROUND(p.variable_pay, 2) AS variable_pay, ROUND(p.overtime_pay, 2) AS overtime_pay,
       ROUND(p.employee_deductions, 2) AS employee_deductions, ROUND(p.employer_contributions, 2) AS employer_contributions,
       ROUND(ROUND(p.employer_cost, 2) / NULLIF(p.employees_paid, 0), 2) AS cost_per_employee,            -- M10
       p.employees_paid AS group_size, g.min_group_size
FROM clean.t09_payroll_dept_month p
JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M09') g
WHERE p.employees_paid >= g.min_group_size;

CREATE OR REPLACE VIEW metrics.t09_payroll_company_month AS
SELECT month, SUM(employees_paid) AS employees_paid,
       ROUND(SUM(gross_pay), 2) AS gross_pay, ROUND(SUM(net_pay), 2) AS net_pay, ROUND(SUM(employer_cost), 2) AS employer_cost,
       ROUND(SUM(fixed_pay), 2) AS fixed_pay, ROUND(SUM(variable_pay), 2) AS variable_pay,
       ROUND(SUM(overtime_pay), 2) AS overtime_pay, ROUND(SUM(employee_deductions), 2) AS employee_deductions,
       ROUND(SUM(employer_contributions), 2) AS employer_contributions,
       ROUND(ROUND(SUM(employer_cost), 2) / NULLIF(SUM(employees_paid), 0), 2) AS cost_per_employee
FROM clean.t09_payroll_dept_month GROUP BY 1;

-- Cost by job level (role level from dim_role), company-wide, groups under 5 people hidden
CREATE OR REPLACE VIEW metrics.t09_payroll_level_month AS
SELECT date_trunc('month', p.period_end_date)::DATE AS month, 'L' || r.level AS job_level,
       COUNT(DISTINCT p.employee_id) AS employees_paid, ROUND(SUM(p.employer_cost), 2) AS employer_cost,
       ROUND(ROUND(SUM(p.employer_cost), 2) / COUNT(DISTINCT p.employee_id), 2) AS cost_per_employee,
       COUNT(DISTINCT p.employee_id) AS group_size, MAX(g.min_group_size) AS min_group_size
FROM clean.fact_payroll p
JOIN wh.dim_role r USING (role_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M10') g
GROUP BY ALL HAVING COUNT(DISTINCT p.employee_id) >= MAX(g.min_group_size);
