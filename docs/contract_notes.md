# Contract notes for 3 tables (Task 1)

The full machine-readable contracts for all 25 data tables are in `pipeline/contracts.py`.
Below, in plain words, what three feeds promise. "Checked where" says which part of the pipeline enforces it.

## fact_task (task board feed) - official data_contracts sheet
| Column | Type | Empty allowed? | Allowed values / rule | Checked where |
|---|---|---|---|---|
| task_id | text | no | unique, format TASK-nnnnn | ETL contract |
| team_id | text | no | must exist in dim_team | warehouse orphan check |
| sprint_id | text | no | must exist in dim_sprint | warehouse orphan check |
| assignee_employee_id | text | no | must exist in dim_employee | DQ-C04 |
| task_type | text | no | Feature, Bug, Chore, Spike | ETL contract |
| priority | text | no | P1, P2, P3, P4 | ETL contract |
| story_points | whole number | no | 1, 2, 3, 5, 8, 13 | ETL contract |
| created_date | date | no | on or before started_date | ETL contract (same-row rule) |
| started_date | date | yes | empty only when status = To Do | ETL contract (same-row rule) |
| due_date | date | no | the sprint end date | ETL contract (type) |
| completed_date | date | yes | required when Done; on or after started_date | ETL contract (same-row rule) + DQ-C09 |
| status | text | no | Done, In Progress, Blocked, To Do, Cancelled | ETL contract |
| reopened_count | whole number | no | 0 or more | ETL contract |

## fact_attrition_risk (AI feed) - official data_contracts sheet
| Column | Type | Empty allowed? | Allowed values / rule | Checked where |
|---|---|---|---|---|
| prediction_id | text | no | unique, format AR-nnnn | ETL contract |
| employee_id | text | no | exists in dim_employee and active | DQ-C04 |
| department_id | text | no | a real department (D00-D10) | ETL contract + orphan check |
| as_of_date | date | no | the same for the whole batch | DQ-C11 (needs other rows, so not row by row) |
| risk_score_12m | decimal | no | between 0 and 1 | ETL contract |
| risk_band | text | no | Low, Medium, High | ETL contract |
| top_reason_1..3 | text | yes | plain English | ETL contract (type) |
| model_version | text | no | any text | ETL contract |

## fact_payroll (payroll engine) - from the data dictionary
| Column | Type | Empty allowed? | Allowed values / rule | Checked where |
|---|---|---|---|---|
| payroll_item_id | text | no | unique | ETL contract |
| run_id | text | no | format PR-YYYY-MM | ETL contract |
| employee_id | text | no | exists in dim_employee | DQ-C04 |
| employee_key | whole number | no | the version valid at the period end | orphan check |
| period_end_date | date | no | a month end | ETL contract (type) |
| department_id | text | no | D00-D10 | ETL contract |
| payable_days, lop_days | decimal | no | 0 to 31 | ETL contract |
| gross_pay, net_pay, employer_cost | decimal | no | 0 or more | ETL contract |
| variable_pay_type | text | yes | empty when no variable pay | ETL contract (type) |
| (employee_id, run_id) | - | - | only one row per person per run | DQ-C03 (needs other rows) |

**Why some rules are not in the ETL:** the ETL judges one row at a time. A rule that needs other rows
("unique per run", "same date for the whole batch") or another table ("exists in dim_employee")
is checked by the quality gatekeeper, where it gets a severity and an owner.
