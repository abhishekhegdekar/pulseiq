# Live data checks (Task 20)

Run: 18 Nov 2026 18:53 UTC · release published 2026-11-18T16:26:44Z · data cut-off 2026-09-30 · API https://pulseiq-metrics-api-fqfz.onrender.com · app https://pulseiq-zenith.streamlit.app

Command: `python -m pipeline.check_live --api https://pulseiq-metrics-api-fqfz.onrender.com --app https://pulseiq-zenith.streamlit.app`

| Check | Result | Pass | Note |
|---|---|---|---|
| 1. Live release = release rebuilt from the checked warehouse | 86 of 86 files identical | ✅ | run python -m pipeline.publish and commit if this fails |
| 2. Quality checks in the live release | 14 run, 5 clean, 0 blocking | ✅ | failing non-blocking checks: DQ-C01 ALERT (1), DQ-C03 EXCLUDE_ROWS (2), DQ-C04 EXCLUDE_ROWS (2), DQ-C05 EXCLUDE_ROWS (4), DQ-C07 EXCLUDE_ROWS (1), DQ-C08 WARN (1), DQ-C10 WARN (2), DQ-C11 EXCLUDE_ROWS (5), DQ-C12 ALERT (1) |
| 3. Payroll on live data vs answer key PQ-09 | 18 of 18 months reconcile (employees paid, gross, net, employer cost) | ✅ |  |
| 4. Finance on live data vs answer key PQ-09 | 12 months tie, 6 explained, 0 unexplained | ✅ | explained = key revenue includes interest income (account 4900); Jun 2026 ledger salary posting ₹18,450 (DQ-C01, Finance to correct) |
| 5. Departments on live data vs reference PQ-13 | 162 department-months; 9 of 9 people and money columns match on every row; task columns: tasks 143/162, tasks_done 143/162, task_completion_rate_pct 157/162 | ✅ | task columns differ only by the 20 tasks quarantined by contracts (docs/department_reconciliation.md); Executive Office and Legal & Compliance are not in the public release (privacy) |
| 6a. Live API /health | HTTP 200, data cut-off 2026-09-30, source published | ✅ |  |
| 6b. Live API /freshness | Data is complete up to 30 Sep 2026: every monthly feed (payroll, headcount, attendance, cl... | ✅ |  |
| 6c. Live API payroll (M09) vs answer key | 18 of 18 months | ✅ |  |
| 6d. Live API revenue (M16) = checked release | 18 of 18 months | ✅ |  |
| 7. Live dashboard answers | HTTP 200, health 'ok' at https://pulseiq-zenith.streamlit.app/~/+/_stcore/health | ✅ |  |

## Payroll, live data vs key

| month               |   key_employees_paid |   employees_paid |   key_payroll_employer_cost |   employer_cost | reconciled   |
|:--------------------|---------------------:|-----------------:|----------------------------:|----------------:|:-------------|
| 2025-04-01 00:00:00 |                  386 |           386.00 |               53,363,392.08 |   53,363,392.08 | True         |
| 2025-05-01 00:00:00 |                  386 |           386.00 |               40,655,815.02 |   40,655,815.02 | True         |
| 2025-06-01 00:00:00 |                  392 |           392.00 |               45,894,752.35 |   45,894,752.35 | True         |
| 2025-07-01 00:00:00 |                  394 |           394.00 |               42,007,407.81 |   42,007,407.81 | True         |
| 2025-08-01 00:00:00 |                  399 |           399.00 |               42,379,943.75 |   42,379,943.75 | True         |
| 2025-09-01 00:00:00 |                  397 |           397.00 |               47,109,100.73 |   47,109,100.73 | True         |
| 2025-10-01 00:00:00 |                  403 |           403.00 |               45,106,613.42 |   45,106,613.42 | True         |
| 2025-11-01 00:00:00 |                  399 |           399.00 |               42,835,467.20 |   42,835,467.20 | True         |
| 2025-12-01 00:00:00 |                  403 |           403.00 |               47,322,486.26 |   47,322,486.26 | True         |
| 2026-01-01 00:00:00 |                  406 |           406.00 |               43,356,745.90 |   43,356,745.90 | True         |
| 2026-02-01 00:00:00 |                  414 |           414.00 |               44,044,038.71 |   44,044,038.71 | True         |
| 2026-03-01 00:00:00 |                  414 |           414.00 |               49,088,022.23 |   49,088,022.23 | True         |
| 2026-04-01 00:00:00 |                  413 |           413.00 |               62,168,025.50 |   62,168,025.50 | True         |
| 2026-05-01 00:00:00 |                  413 |           413.00 |               47,694,768.74 |   47,694,768.74 | True         |
| 2026-06-01 00:00:00 |                  421 |           421.00 |               54,664,233.35 |   54,664,233.35 | True         |
| 2026-07-01 00:00:00 |                  427 |           427.00 |               48,980,037.26 |   48,980,037.26 | True         |
| 2026-08-01 00:00:00 |                  429 |           429.00 |               49,395,920.24 |   49,395,920.24 | True         |
| 2026-09-01 00:00:00 |                  444 |           444.00 |               55,519,621.87 |   55,519,621.87 | True         |

## Finance, live data vs key (differences, ₹)

| month               |   d_revenue |   other_income |   d_expense |   d_profit |   d_bank |   d_receivables | status    |
|:--------------------|------------:|---------------:|------------:|-----------:|---------:|----------------:|:----------|
| 2025-04-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2025-05-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2025-06-01 00:00:00 |  177,726.00 |     177,726.00 |        0.00 |       0.00 |     0.00 |            0.00 | explained |
| 2025-07-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2025-08-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2025-09-01 00:00:00 |  309,626.00 |     309,626.00 |        0.00 |       0.00 |     0.00 |            0.00 | explained |
| 2025-10-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2025-11-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2025-12-01 00:00:00 |  266,611.00 |     266,611.00 |        0.00 |       0.00 |     0.00 |            0.00 | explained |
| 2026-01-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2026-02-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2026-03-01 00:00:00 |  237,672.00 |     237,672.00 |        0.00 |       0.00 |     0.00 |            0.00 | explained |
| 2026-04-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2026-05-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2026-06-01 00:00:00 |  400,322.00 |     400,322.00 |  -18,450.00 |  18,450.00 |     0.00 |            0.00 | explained |
| 2026-07-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2026-08-01 00:00:00 |        0.00 |           0.00 |        0.00 |       0.00 |     0.00 |            0.00 | tie       |
| 2026-09-01 00:00:00 |  333,495.00 |     333,495.00 |        0.00 |       0.00 |     0.00 |            0.00 | explained |

## Departments, live data vs reference: rows matching per column

| column                   |   rows matching |   rows |
|:-------------------------|----------------:|-------:|
| employer_cost            |             162 |    162 |
| employees_paid           |             162 |    162 |
| overtime_hours           |             162 |    162 |
| attendance_rate          |             162 |    162 |
| headcount_end            |             162 |    162 |
| hires                    |             162 |    162 |
| exits                    |             162 |    162 |
| tasks                    |             143 |    162 |
| tasks_done               |             143 |    162 |
| task_completion_rate_pct |             157 |    162 |
| cost_per_head            |             162 |    162 |
| overtime_share_pct       |             162 |    162 |
