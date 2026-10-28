-- =====================================================================================
-- Task 6 (PQ-06) - Attendance and leave trends
-- Builds on the Task 4 metric layer. Same rules: read the CLEAN layer, department through
-- employee_key, carry group_size + min_group_size, never return a group under the minimum.
--
-- Denominator rule: every rate is divided by SCHEDULED DAYS (= working days the person was
-- expected at work that month: weekends and public holidays are already removed by HR).
-- So a month with 3 holidays is compared fairly with a month with none.
-- =====================================================================================

-- -------------------------------------------------------------------------------------
-- Calendar: working days, weekday holidays and long weekends per month
--   long weekend  = a public holiday on a Monday or Friday (3 days off in a row)
--   bridge day    = a public holiday on a Tuesday or Thursday (people often take the day between)
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW metrics.t06_calendar_month AS
SELECT month_start_date AS month,
       COUNT(*) FILTER (is_working_day = 'Y')                                              AS working_days,
       COUNT(*) FILTER (is_holiday = 'Y' AND is_weekend = 'N')                             AS weekday_holidays,
       COUNT(*) FILTER (is_holiday = 'Y' AND day_of_week IN ('Monday', 'Friday'))          AS long_weekends,
       COUNT(*) FILTER (is_holiday = 'Y' AND day_of_week IN ('Tuesday', 'Thursday'))       AS bridge_days,
       COALESCE(string_agg(strftime(date, '%a %d %b'), ', ' ORDER BY date) FILTER (is_holiday = 'Y'), '') AS holiday_dates
FROM wh.dim_date
WHERE month_start_date BETWEEN (SELECT MIN(date_trunc('month', period_end_date)) FROM clean.fact_attendance_monthly)
                           AND (SELECT MAX(date_trunc('month', period_end_date)) FROM clean.fact_attendance_monthly)
GROUP BY 1;

-- -------------------------------------------------------------------------------------
-- Attendance ingredients per department and month (sums, so any filter can re-add them)
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.t06_attendance_dept_month AS
SELECT date_trunc('month', a.period_end_date)::DATE AS month, e.department_id,
       COUNT(DISTINCT a.employee_id)  AS employees,
       SUM(a.scheduled_days)          AS scheduled_days,
       SUM(a.present_days)            AS present_days,
       SUM(a.half_days_unpaid)        AS half_days_unpaid,
       SUM(a.paid_leave_days)         AS paid_leave_days,
       SUM(a.unpaid_absence_days)     AS unpaid_absence_days,
       SUM(a.wfh_days)                AS wfh_days,
       SUM(a.late_arrivals)           AS late_arrivals,
       SUM(a.overtime_hours)          AS overtime_hours,
       COUNT(*) FILTER (a.overtime_hours > 0) AS employees_with_overtime
FROM clean.fact_attendance_monthly a
JOIN wh.dim_employee e ON e.employee_key = a.employee_key
GROUP BY 1, 2;

-- M13 / M14 definitions are reused exactly; the extra columns are the ingredients behind them.
CREATE OR REPLACE VIEW metrics.t06_attendance_dept_month AS
SELECT a.month, a.department_id, d.department_name, a.employees,
       a.scheduled_days, a.present_days, a.half_days_unpaid, a.paid_leave_days, a.unpaid_absence_days,
       a.wfh_days, a.late_arrivals, a.overtime_hours, a.employees_with_overtime,
       ROUND((a.present_days + 0.5 * a.half_days_unpaid) / NULLIF(a.scheduled_days, 0), 4) AS attendance_rate,  -- M13
       ROUND(a.late_arrivals / NULLIF(a.present_days, 0), 4)                              AS late_arrival_rate, -- M14
       ROUND(a.paid_leave_days / NULLIF(a.scheduled_days, 0), 4)                          AS paid_leave_share,
       ROUND(a.overtime_hours / NULLIF(a.employees, 0), 2)                                AS overtime_hours_per_employee,
       a.employees AS group_size, g.min_group_size
FROM clean.t06_attendance_dept_month a
JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M13') g
WHERE a.employees >= g.min_group_size;

-- Company level: every department, including ones too small to show on their own
CREATE OR REPLACE VIEW metrics.t06_attendance_company_month AS
SELECT a.month, SUM(a.employees) AS employees,
       SUM(a.scheduled_days) AS scheduled_days, SUM(a.present_days) AS present_days,
       SUM(a.half_days_unpaid) AS half_days_unpaid, SUM(a.paid_leave_days) AS paid_leave_days,
       SUM(a.unpaid_absence_days) AS unpaid_absence_days, SUM(a.wfh_days) AS wfh_days,
       SUM(a.late_arrivals) AS late_arrivals, SUM(a.overtime_hours) AS overtime_hours,
       SUM(a.employees_with_overtime) AS employees_with_overtime,
       ROUND((SUM(a.present_days) + 0.5 * SUM(a.half_days_unpaid)) / NULLIF(SUM(a.scheduled_days), 0), 4) AS attendance_rate,
       ROUND(SUM(a.late_arrivals) / NULLIF(SUM(a.present_days), 0), 4)                                  AS late_arrival_rate,
       ROUND(SUM(a.paid_leave_days) / NULLIF(SUM(a.scheduled_days), 0), 4)                              AS paid_leave_share,
       ROUND(SUM(a.overtime_hours) / NULLIF(SUM(a.employees), 0), 2)                                    AS overtime_hours_per_employee,
       SUM(a.employees) AS group_size, MAX(g.min_group_size) AS min_group_size
FROM clean.t06_attendance_dept_month a
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M13') g
GROUP BY 1;

-- -------------------------------------------------------------------------------------
-- Leave days by type, per department and month
--   * only Approved requests (rejected / cancelled leave was never taken; pending is shown apart)
--   * a request is spread over the WORKING days it covers, so a leave from 28 Mar to 3 Apr
--     counts in March and April (this matches the 'days' column of fact_leave)
--   * DQ-C10 found 2 requests with end before start (dates typed the wrong way round):
--     we read the earlier date as the start instead of dropping them
--   * privacy: maternity and bereavement leave are grouped as 'Special leave'. In a team of
--     15 a single maternity leave would point at one person; the group still explains the dip.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW clean.t06_leave_day AS
SELECT l.leave_request_id, l.employee_id, e.department_id, l.status, l.leave_type_code,
       CASE l.leave_type_code WHEN 'CL' THEN 'Casual' WHEN 'SL' THEN 'Sick' WHEN 'EL' THEN 'Earned'
                              WHEN 'LOP' THEN 'Loss of pay' ELSE 'Special leave' END AS leave_group,
       d.date, d.month_start_date AS month
FROM wh.fact_leave l
JOIN wh.dim_employee e ON e.employee_key = l.employee_key
JOIN wh.dim_date d ON d.date BETWEEN LEAST(l.start_date, l.end_date) AND GREATEST(l.start_date, l.end_date)
                  AND d.is_working_day = 'Y';

CREATE OR REPLACE VIEW metrics.t06_leave_days_by_type AS
WITH x AS (SELECT month, department_id, leave_group, COUNT(*) AS leave_days
           FROM clean.t06_leave_day WHERE status = 'Approved' GROUP BY ALL)
SELECT x.month, x.department_id, d.department_name, x.leave_group, x.leave_days,
       a.employees AS group_size, g.min_group_size
FROM x
JOIN clean.t06_attendance_dept_month a USING (month, department_id)      -- months with attendance only
JOIN wh.dim_department d USING (department_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M13') g
WHERE a.employees >= g.min_group_size;

CREATE OR REPLACE VIEW metrics.t06_leave_days_by_type_company AS
SELECT l.month, l.leave_group, COUNT(*) AS leave_days
FROM clean.t06_leave_day l
WHERE l.status = 'Approved' AND l.month IN (SELECT month FROM clean.t06_attendance_dept_month)
GROUP BY ALL;

-- Cross-check: paid leave in attendance vs approved / pending paid leave requests (company, per month)
CREATE OR REPLACE VIEW metrics.t06_leave_vs_attendance AS
WITH req AS (SELECT month,
                    COUNT(*) FILTER (status = 'Approved' AND leave_type_code <> 'LOP') AS approved_paid_leave_days,
                    COUNT(*) FILTER (status = 'Pending'  AND leave_type_code <> 'LOP') AS pending_paid_leave_days
             FROM clean.t06_leave_day GROUP BY 1)
SELECT a.month, a.paid_leave_days AS attendance_paid_leave_days,
       COALESCE(r.approved_paid_leave_days, 0) AS approved_paid_leave_days,
       COALESCE(r.pending_paid_leave_days, 0)  AS pending_paid_leave_days,
       a.paid_leave_days - COALESCE(r.approved_paid_leave_days, 0) AS gap_days
FROM metrics.t06_attendance_company_month a
LEFT JOIN req r USING (month);
