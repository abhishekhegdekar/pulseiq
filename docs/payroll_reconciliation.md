# Payroll reconciliation (Task 9)

Produced by `python -m pipeline.reconcile_payroll` (step 5 of `run_pipeline.py`).
Our totals come from the metric layer (`metrics.t09_payroll_company_month`, bad rows excluded); the key is
`unlock_PQ-09_reconciliation_answer_key.csv` (kept out of Git). Differences are ours − key, in rupees.

| Month | Employees ours / key | Gross diff before exclusions | Gross diff | Net diff | Employer cost diff | Payroll | Ledger salary diff | Ledger |
|---|---|---|---|---|---|---|---|---|
| Apr 2025 | 386 / 386 | 0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| May 2025 | 386 / 386 | 60,013.15 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Jun 2025 | 392 / 392 | -0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Jul 2025 | 394 / 394 | -0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Aug 2025 | 399 / 399 | 0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Sep 2025 | 397 / 397 | -0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Oct 2025 | 403 / 403 | 0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Nov 2025 | 399 / 399 | 0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Dec 2025 | 403 / 403 | 96,527.42 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Jan 2026 | 406 / 406 | 0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Feb 2026 | 414 / 414 | 153,011.89 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Mar 2026 | 414 / 414 | 0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Apr 2026 | 413 / 413 | 96,015.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| May 2026 | 413 / 413 | 0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Jun 2026 | 421 / 421 | -0.00 | 0.00 | 0.00 | 0.00 | ✅ | 18,450.00 | ⚠️ explained |
| Jul 2026 | 427 / 427 | -0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Aug 2026 | 429 / 429 | -0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |
| Sep 2026 | 444 / 444 | 0.00 | 0.00 | 0.00 | 0.00 | ✅ | 0.00 | ✅ |

**18 of 18 months reconcile** on employees paid, gross, net and employer cost after the exclusions below.

**Remaining difference:** June 2026 ledger salary expense is ₹18,450.00 above the payroll run. Payroll matches the key;
the ledger journal is wrong (DQ-C01 alert, planted issue DQ-04). Finance corrects the journal; payroll is not changed.

## Excluded rows

| Row id | Check | Reason | Payroll run | Month | Department |
|---|---|---|---|---|---|
| PI-X0001 | DQ-C03 | duplicate of EMP-0194 in PR-2026-02 | PR-2026-02 | Feb 2026 | Product & Design |
| PI-X0002 | DQ-C03 | duplicate of EMP-0598 in PR-2025-05 | PR-2025-05 | May 2025 | Finance & Accounts |
| PI-X0003 | DQ-C04 | fact_payroll: EMP-9001 not in dim_employee | PR-2026-04 | Apr 2026 | Engineering |
| PI-X0004 | DQ-C04 | fact_payroll: EMP-9002 not in dim_employee | PR-2025-12 | Dec 2025 | Operations & IT |

| Check | Rows | Gross removed | Net removed | Employer cost removed |
|---|---|---|---|---|
| DQ-C03 Duplicate payroll row (same employee, same run) | 2 | 213,025.04 | 195,166.42 | 216,625.04 |
| DQ-C04 Employee id not in dim_employee (orphan) | 2 | 192,542.42 | 190,342.42 | 194,342.42 |

Why: a duplicate pays one person twice in a run (keep the first row, drop the copy); an orphan id has no
person or department behind it, so its cost cannot be assigned until HR confirms it. Rows stay in the warehouse;
every metric leaves them out. The dashboard shows amounts per check only, never per row.
