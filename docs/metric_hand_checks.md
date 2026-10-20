# 5 metrics checked by hand (Task 4)

Ingredients printed by `python -m tests.hand_checks` straight from the warehouse tables (not from the views);
I redid each calculation on a calculator.

| # | Metric | Group | My calculator | Metric view | Equal? |
|---|---|---|---|---|---|
| 1 | M01 Headcount | Engineering, Sep 2026 | 160 + 9 − 2 + 0 − 0 = **167** | 167 | ✅ |
| 2 | M04 Attrition rate (monthly) | Engineering, Sep 2026 | 2 ÷ 160 × 100 = **1.25%** | 1.25% | ✅ |
| 3 | M10 Cost per head | Legal & Compliance, Sep 2026 | 1,563,384.45 ÷ 11 = **142,125.86** | 142,125.86 | ✅ |
| 4 | M13 Attendance rate | Human Resources, Sep 2026 | (400 + 0.5 × 1) ÷ 418 = **0.9581** | 0.9581 | ✅ |
| 5 | M22 Task completion rate | Team T01, sprint SP-01 | 50 ÷ 55 × 100 = **90.91%** | 90.91% | ✅ |

Extra proof: company payroll (gross, net, employer cost, employees paid) from `metrics.m09_payroll_cost_company`
matches the official reconciliation key for all 18 months to the paisa (checked when the vault file is opened at PQ-09).
