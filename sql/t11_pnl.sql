-- =====================================================================================
-- Task 11 (PQ-11) - Profit and loss, and expense analytics
--
-- GROUP vs DETAIL ACCOUNTS
--   dim_account has 5 group rows (1000 Assets, 2000 Liabilities, 3000 Equity, 4000 Income, 5000 Expenses).
--   They are headings: is_group = 'Y'. Every view below keeps only is_group = 'N', so a heading and its
--   children can never be added together. metrics.t11_checks proves no journal line sits on a heading.
--
-- SIGNS
--   In the ledger debits are positive. Income is a credit, so income = -SUM(signed amount).
--   All amounts in these views are shown the natural way round: revenue and expenses are both positive.
--
-- VENDOR SPEND uses amount_excl_gst, not total_amount: GST is recoverable (account 1200) and is not a cost.
--   This also avoids the one bill with a wrong total (EXP-00371, DQ-C08): its amount before GST is correct.
-- =====================================================================================

CREATE OR REPLACE VIEW clean.t11_pnl_line AS
SELECT strptime(l.posting_period, '%Y-%m')::DATE AS month, a.account_code, a.account_name, a.account_type,
       CASE WHEN a.account_code BETWEEN 4001 AND 4004 THEN 'Revenue'
            WHEN a.account_type = 'INCOME' THEN 'Other income'
            WHEN a.account_code BETWEEN 5001 AND 5005 THEN 'Payroll'
            WHEN a.account_code BETWEEN 5101 AND 5112 THEN 'Operating expenses'
            ELSE 'Depreciation and bank charges' END AS section,
       SUM(CASE WHEN a.account_type = 'INCOME' THEN -l.signed_amount_debit_positive
                ELSE l.signed_amount_debit_positive END) AS amount
FROM wh.fact_ledger l
JOIN wh.dim_account a USING (account_code)
WHERE a.statement = 'Profit & Loss' AND a.is_group = 'N'
GROUP BY ALL;

-- One row per month: the P&L in columns
CREATE OR REPLACE VIEW metrics.t11_pnl_month AS
WITH x AS (
    SELECT month,
           COALESCE(SUM(amount) FILTER (section = 'Revenue'), 0)                       AS revenue,
           COALESCE(SUM(amount) FILTER (section = 'Other income'), 0)                  AS other_income,
           COALESCE(SUM(amount) FILTER (section = 'Payroll'), 0)                       AS payroll_expense,
           COALESCE(SUM(amount) FILTER (section = 'Operating expenses'), 0)            AS operating_expenses,
           COALESCE(SUM(amount) FILTER (section = 'Depreciation and bank charges'), 0) AS depreciation_and_bank
    FROM clean.t11_pnl_line GROUP BY 1)
SELECT month, ROUND(revenue, 2) AS revenue, ROUND(other_income, 2) AS other_income,
       ROUND(payroll_expense, 2) AS payroll_expense, ROUND(operating_expenses, 2) AS operating_expenses,
       ROUND(depreciation_and_bank, 2) AS depreciation_and_bank,
       ROUND(payroll_expense + operating_expenses + depreciation_and_bank, 2) AS total_expense,
       ROUND(revenue + other_income - payroll_expense - operating_expenses - depreciation_and_bank, 2) AS net_profit,
       ROUND(100.0 * (revenue + other_income - payroll_expense - operating_expenses - depreciation_and_bank)
             / NULLIF(revenue, 0), 2) AS margin_pct,
       ROUND(100.0 * payroll_expense / NULLIF(revenue, 0), 2) AS payroll_pct_of_revenue
FROM x;

-- One row per month and account: the lines of the P&L table
CREATE OR REPLACE VIEW metrics.t11_pnl_statement AS
SELECT month, section,
       CASE section WHEN 'Revenue' THEN 1 WHEN 'Other income' THEN 2 WHEN 'Payroll' THEN 3
                    WHEN 'Operating expenses' THEN 4 ELSE 5 END AS section_order,
       account_code, account_name, ROUND(amount, 2) AS amount
FROM clean.t11_pnl_line;

-- Vendor bills by month. Amount before GST, so it adds up to the ledger expense accounts.
CREATE OR REPLACE VIEW metrics.t11_vendor_month AS
SELECT date_trunc('month', e.expense_date)::DATE AS month, e.vendor_id, v.vendor_name,
       e.category_account AS account_code, a.account_name AS category,
       COUNT(*) AS bills, ROUND(SUM(e.amount_excl_gst), 2) AS spend,
       COUNT(*) FILTER (e.status = 'UNPAID') AS unpaid_bills
FROM wh.fact_expense e
JOIN wh.dim_vendor v USING (vendor_id)
JOIN wh.dim_account a ON a.account_code = e.category_account
GROUP BY ALL;

-- How the chart of accounts splits into headings and detail (shown on the page)
CREATE OR REPLACE VIEW metrics.t11_account_groups AS
SELECT a.is_group, a.statement, COUNT(DISTINCT a.account_code) AS accounts, COUNT(l.line_id) AS journal_lines
FROM wh.dim_account a LEFT JOIN wh.fact_ledger l USING (account_code)
GROUP BY ALL;

-- Tie-out inside the books: each row is the same total reached two ways
CREATE OR REPLACE VIEW metrics.t11_checks AS
WITH p AS (SELECT SUM(revenue) AS revenue, SUM(other_income) AS other_income, SUM(total_expense) AS total_expense,
                  SUM(net_profit) AS net_profit, SUM(operating_expenses) AS operating_expenses FROM metrics.t11_pnl_month),
x(sort_order, check_name, value_a, value_b) AS (
    SELECT 1, 'Journal lines posted to group accounts (must be 0)', 0.0,
           (SELECT COUNT(*) FROM wh.fact_ledger l JOIN wh.dim_account a USING (account_code) WHERE a.is_group = 'Y')::DOUBLE
    UNION ALL SELECT 2, 'Revenue: this page vs governed metric M16', revenue, (SELECT SUM(revenue) FROM metrics.m16_revenue) FROM p
    UNION ALL SELECT 3, 'Net profit: this page vs governed metric M17', net_profit, (SELECT SUM(net_profit) FROM metrics.m17_net_profit) FROM p
    UNION ALL SELECT 4, 'Net profit = revenue + other income - total expense', net_profit, revenue + other_income - total_expense FROM p
    UNION ALL SELECT 5, 'Vendor bills before GST vs ledger accounts 5101-5112', (SELECT SUM(spend) FROM metrics.t11_vendor_month), operating_expenses FROM p
    UNION ALL SELECT 6, 'Net profit vs net movement on the balance sheet', net_profit,
           (SELECT SUM(l.signed_amount_debit_positive) FROM wh.fact_ledger l JOIN wh.dim_account a USING (account_code)
            WHERE a.statement = 'Balance Sheet' AND l.source_type <> 'OPENING') FROM p)
SELECT sort_order, check_name, ROUND(value_a, 2) AS value_a, ROUND(value_b, 2) AS value_b,
       ROUND(value_a - value_b, 2) AS difference,
       CASE WHEN ABS(value_a - value_b) <= 0.01 THEN 'TIES' ELSE 'DIFFERENCE' END AS status
FROM x;
