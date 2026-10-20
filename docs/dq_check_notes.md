# Quality checks in plain English (Task 3)

| Check | What could go wrong (plain English) | Severity | Action | Found in this load |
|---|---|---|---|---|
| DQ-C01 Payroll equals ledger | Finance books a different salary cost than payroll paid, so HR and Finance report different numbers | Critical | ALERT | 1 month (Jun 2026: ledger 18,450.00 above payroll) |
| DQ-C02 Ledger balanced | A journal entry where debits ≠ credits: money appears or vanishes | Critical | BLOCK | 0 |
| DQ-C03 Unique payroll rows | Someone is paid twice in the same run | Critical | EXCLUDE_ROWS | 2 (PI-X0001, PI-X0002) |
| DQ-C04 No orphan employees | Pay or attendance for an employee who does not exist (error or fraud) | Critical | EXCLUDE_ROWS | 2 (PI-X0003, PI-X0004) |
| DQ-C05 No attendance after exit | Attendance recorded after someone left | Warning | EXCLUDE_ROWS | 4 (FA-X0001-4) |
| DQ-C06 Unpaid leave deducted | Unpaid days not deducted from pay | Warning | WARN | 0 |
| DQ-C07 Invoice arithmetic | Paid more than billed, negative balance | Warning | EXCLUDE_ROWS | 1 (INV-00385) |
| DQ-C08 Expense arithmetic | Bill total ≠ amount + GST | Warning | WARN | 1 (EXP-00371) |
| DQ-C09 Task dates sensible | Finished before started, or Done with no date | Warning | EXCLUDE_ROWS | 0 in warehouse (the 20 bad tasks were already quarantined by the ETL contract) |
| DQ-C10 Leave dates sensible | Leave ends before it starts | Warning | WARN | 2 (LR-000025, LR-002286) |
| DQ-C11 AI feeds are fresh | Old risk scores shown as today's | Warning | EXCLUDE_ROWS | 5 (AR-0119, 0221, 0238, 0278, 0279) |
| DQ-C12 History does not overlap | Two versions of one person valid on the same day: facts counted twice | Critical | ALERT | 1 (employee_key 100000) |
| DQ-C13 Pipeline freshness | Last good load is older than 24 h: dashboards are stale | Critical | BLOCK | 0 |
| DQ-C14 Minimum group size | A group so small it reveals one person's pay | Critical | BLOCK | 0 |

Every check was proven by planting a bad row in a copy of the database: `python -m tests.test_dq_checks`
(14 of 14 caught their planted row).

## Comparison with the 11 planted issues (vault opened AFTER the checks ran)
Run `python -m pipeline.compare_known_issues`.

| Planted issue | Caught by |
|---|---|
| DQ-01 attendance after exit | DQ-C05 |
| DQ-02 duplicate payroll | DQ-C03 |
| DQ-03 orphan payroll rows | DQ-C04 |
| DQ-04 payroll/ledger mismatch | DQ-C01 |
| DQ-05 overpaid invoice | DQ-C07 |
| DQ-06 completed before started | ETL contract (quarantine.fact_task) |
| DQ-07 Done without date | ETL contract (quarantine.fact_task) |
| DQ-08 leave end before start | DQ-C10 |
| DQ-09 stale predictions | DQ-C11 |
| DQ-10 expense total mismatch | DQ-C08 |
| DQ-11 overlapping employee history | DQ-C12 |

**Missed: none (11 of 11).** Notes:
* DQ-06 and DQ-07 were caught one step earlier than the vault expects: the official fact_task contract already
  forbids them, so the ETL quarantined the 20 rows and DQ-C09 correctly finds 0 in the warehouse.
* My first version of DQ-C01 reported **5** bad months, not 1: the duplicate and orphan payroll rows also made
  payroll differ from the ledger. I changed C01 to leave out C03/C04 rows first, so it now points only to the real
  ledger problem (June 2026).
* DQ-C11 compares dates to the newest batch in the feed, not to today's date, because this is a fixed extract.
