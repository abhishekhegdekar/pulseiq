-- =====================================================================================
-- Task 14 (PQ-14) - AI signals. Everything here is AI output for human review, not fact.
--
-- ANOMALIES are leads, not proof (M26 caveat). money_at_risk is an ESTIMATE of exposure and exists only for
--   payroll rows: attendance rows are blank by contract, so they are never shown as zero rupees.
--   Privacy: a PAYROLL reason with fewer than 5 flags would show about one person's pay, so those reasons are
--   rolled up into 'Other payroll reasons'. Attendance rows carry no money, so they are not rolled up.
--   Totals always include every flag. No employee id ever leaves this file.
--
-- FORECASTS: all 72 forecast rows are for Oct 2026 - Mar 2027, after the data cut-off (30 Sep 2026).
--   So M28 has NO measured month yet and the kit's forecast error cannot be calculated honestly.
--   The rows stay 'waiting for actuals'.
--
-- BACKTEST: to still say something true about accuracy, t14_method_backtest re-runs the same published method
--   (linear trend on the last 36 months + half-strength seasonality) as if we stood at an earlier month, and
--   compares with what really happened. Trained through Sep 2026 it reproduces the feed's 6 numbers exactly,
--   which is the proof that it is the same method. It is MY calculation, and is labelled as that.
--   The naive baseline is 'next month equals the last known month'. A forecast must beat it to earn trust.
-- =====================================================================================

CREATE OR REPLACE VIEW metrics.t14_anomaly_by_reason AS
WITH code(reason_code, reason_label) AS (VALUES
    ('STATISTICAL_OUTLIER', 'Unusual mix of pay amounts'), ('GROSS_ABOVE_NORM', 'Gross far above normal pay'),
    ('GROSS_BELOW_EXPECTED', 'Gross well below fixed pay'), ('NEGATIVE_NET_PAY', 'Deductions exceed gross pay'),
    ('ZERO_PAY', 'Active employee with zero pay'), ('OVERTIME_ABOVE_CAP', 'Overtime above the 50-hour cap'),
    ('PF_NOT_DEDUCTED', 'Provident fund not deducted'), ('PATTERN_SHIFT', 'Attendance pattern changed sharply'),
    ('NO_ATTENDANCE', 'No attendance for a whole month'), ('LONG_UNPAID_ABSENCE', 'Long unpaid absence'),
    ('FREQUENT_LATE', 'Frequent late arrivals')),
x AS (
    SELECT CASE a.source_dataset WHEN 'payroll_monthly_features' THEN 'Payroll' ELSE 'Attendance' END AS source,
           a.reason_code, COUNT(*) AS flags, SUM(a.money_at_risk) AS money_at_risk, AVG(a.anomaly_score) AS avg_score
    FROM clean.fact_anomaly a WHERE a.flagged = 'Y' GROUP BY 1, 2),
y AS (
    SELECT source,
           CASE WHEN source = 'Payroll' AND flags < 5 THEN 'Other payroll reasons (each under 5 flags)'
                ELSE COALESCE(c.reason_label, x.reason_code) END AS reason,
           SUM(flags) AS flags, SUM(money_at_risk) AS money_at_risk, SUM(avg_score * flags) AS score_sum
    FROM x LEFT JOIN code c USING (reason_code) GROUP BY 1, 2)
SELECT source, reason, flags, ROUND(money_at_risk, 2) AS money_at_risk, ROUND(score_sum / flags, 3) AS avg_score,
       CASE WHEN money_at_risk IS NOT NULL THEN RANK() OVER (ORDER BY money_at_risk DESC NULLS LAST) END AS money_rank
FROM y;

-- Actuals and forecasts side by side, for the charts (company level only)
CREATE OR REPLACE VIEW metrics.t14_forecast_vs_actual AS
SELECT 'headcount_end' AS metric, month, headcount AS actual, NULL::DOUBLE AS forecast,
       NULL::DOUBLE AS lower_80, NULL::DOUBLE AS upper_80
FROM metrics.m01_headcount_company
WHERE month >= (SELECT MIN(month) FROM metrics.m09_payroll_cost_company)
UNION ALL
SELECT 'attrition_rate_monthly_pct', month, attrition_rate_pct, NULL, NULL, NULL
FROM metrics.m04_attrition_rate_monthly_company
WHERE month >= (SELECT MIN(month) FROM metrics.m09_payroll_cost_company)
UNION ALL
SELECT metric, forecast_month, NULL, forecast_value, lower_80, upper_80
FROM wh.fact_forecast WHERE department_id = 'ALL';

-- The kit's forecast error: M28 at company level. Every row says 'waiting for actuals' until the months happen.
CREATE OR REPLACE VIEW metrics.t14_forecast_error AS
SELECT m.forecast_month, m.forecast_value, f.lower_80, f.upper_80, m.actual_value, m.abs_pct_error, m.status
FROM metrics.m28_forecast_mape m
JOIN wh.fact_forecast f ON f.forecast_month = m.forecast_month AND f.department_id = m.department_id AND f.metric = 'headcount_end'
WHERE m.department_id = 'ALL';

-- Backtest of the published method from three starting points
CREATE OR REPLACE VIEW metrics.t14_method_backtest AS
WITH h AS (SELECT month, headcount, ROW_NUMBER() OVER (ORDER BY month) AS t FROM metrics.m01_headcount_company),
o(origin) AS (VALUES (DATE '2025-09-01'), (DATE '2026-03-01'), (DATE '2026-09-01')),
tr AS (SELECT o.origin, h.* FROM o JOIN h ON h.month > o.origin - INTERVAL 36 MONTH AND h.month <= o.origin),
fit AS (SELECT origin, REGR_SLOPE(headcount, t) AS b, REGR_INTERCEPT(headcount, t) AS a, MAX(t) AS last_t,
               ARG_MAX(headcount, t) AS last_actual
        FROM tr GROUP BY 1),
season AS (SELECT tr.origin, month(tr.month) AS cal_month, AVG(tr.headcount - (f.a + f.b * tr.t)) AS seasonal
           FROM tr JOIN fit f USING (origin) GROUP BY 1, 2),
steps AS (SELECT f.*, s.step, (f.origin + (s.step * INTERVAL 1 MONTH))::DATE AS month
          FROM fit f CROSS JOIN range(1, 7) AS s(step))
SELECT strftime(st.origin, '%b %Y') AS trained_through, st.origin, st.step AS months_ahead, st.month,
       ROUND(st.a + st.b * (st.last_t + st.step) + 0.5 * se.seasonal, 1) AS method_forecast,
       st.last_actual AS naive_forecast, h.headcount AS actual,
       ROUND(100.0 * ABS(h.headcount - (st.a + st.b * (st.last_t + st.step) + 0.5 * se.seasonal)) / h.headcount, 2) AS method_error_pct,
       ROUND(100.0 * ABS(h.headcount - st.last_actual) / h.headcount, 2) AS naive_error_pct
FROM steps st
JOIN season se ON se.origin = st.origin AND se.cal_month = month(st.month)
LEFT JOIN h ON h.month = st.month;

CREATE OR REPLACE VIEW metrics.t14_backtest_summary AS
SELECT trained_through, MIN(origin) AS origin, COUNT(actual) AS months_measured,
       ROUND(AVG(method_error_pct), 2) AS method_mape, ROUND(AVG(naive_error_pct), 2) AS naive_mape
FROM metrics.t14_method_backtest WHERE actual IS NOT NULL GROUP BY 1;
