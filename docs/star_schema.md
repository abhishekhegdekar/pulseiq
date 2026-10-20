# PulseIQ star schema (Task 2)

Facts sit in the middle; each points to the dimensions that describe it.
`employee_key` identifies **one version** of a person (slowly changing dimension, type 2),
so a fact always joins to the department/role the person had **at that time**.

```mermaid
erDiagram
    dim_employee ||--o{ fact_payroll : "employee_key"
    dim_employee ||--o{ fact_attendance_monthly : "employee_key"
    dim_employee ||--o{ fact_leave : "employee_key"
    dim_employee ||--o{ fact_attrition_risk : "employee_key"
    dim_employee ||--o{ fact_task : "assignee_employee_key (looked up on due_date)"
    dim_employee ||--o{ fact_anomaly : "employee_key (looked up on period end)"
    dim_date ||--o{ fact_payroll : "date_key = month end"
    dim_date ||--o{ fact_attendance_monthly : "date_key = month end"
    dim_date ||--o{ fact_headcount_monthly : "date_key = month end"
    dim_date ||--o{ fact_ledger : "date_key"
    dim_date ||--o{ fact_invoice : "invoice_date_key"
    dim_date ||--o{ fact_expense : "expense_date_key"
    dim_date ||--o{ fact_leave : "start_date_key / end_date_key"
    dim_department ||--o{ fact_headcount_monthly : "department_id"
    dim_department ||--o{ fact_payroll : "department_id"
    dim_department ||--o{ fact_ledger : "cost_center_department_id"
    dim_department ||--o{ fact_expense : "department_id"
    dim_department ||--o{ fact_attrition_risk : "department_id"
    dim_role ||--o{ fact_payroll : "role_id"
    dim_leave_type ||--o{ fact_leave : "leave_type_code"
    dim_account ||--o{ fact_ledger : "account_code"
    dim_account ||--o{ fact_invoice : "service_line_account"
    dim_account ||--o{ fact_expense : "category_account"
    dim_client ||--o{ fact_invoice : "client_id"
    fact_invoice ||--o{ fact_invoice_payment : "invoice_id"
    dim_vendor ||--o{ fact_expense : "vendor_id"
    dim_team ||--o{ fact_task : "team_id"
    dim_sprint ||--o{ fact_task : "sprint_id"
    dim_location ||--o{ dim_employee : "work_location"

    dim_employee {
        int employee_key PK "one row per VERSION of a person"
        string employee_id "the person (same across versions)"
        string department_id
        string role_id
        date valid_from
        date valid_to
        string is_current
    }
    fact_payroll {
        string payroll_item_id PK
        int employee_key FK
        int date_key FK
        double employer_cost
    }
    fact_headcount_monthly {
        int date_key PK
        string department_id PK
        int headcount_end
    }
```

## Facts and the dimensions they point to

| Fact | Grain (one row = ) | Dimensions |
|---|---|---|
| fact_payroll | one employee, one payroll month | dim_employee (employee_key), dim_date, dim_department, dim_role |
| fact_attendance_monthly | one employee, one month | dim_employee (employee_key), dim_date, dim_department |
| fact_leave | one leave request | dim_employee (employee_key), dim_leave_type, dim_date (start, end) |
| fact_headcount_monthly | one department, one month | dim_department, dim_date |
| fact_ledger | one journal line | dim_account, dim_department (cost centre), dim_date |
| fact_invoice / fact_invoice_payment | one invoice / one payment | dim_client, dim_account, dim_date |
| fact_expense | one bill | dim_vendor, dim_account, dim_department, dim_date |
| fact_task | one task | dim_team, dim_sprint, dim_employee (looked-up key) |
| fact_anomaly / fact_attrition_risk / fact_forecast | one AI result | dim_employee, dim_department, dim_date |

## Results
* Every warehouse table has a primary key (`ALTER TABLE ... ADD PRIMARY KEY`).
* 38 relationships checked: **0 unexplained orphans** (4 explained sets, see `audit.orphan_check`).
* Row counts: every warehouse table equals the rows that passed Task 1 (`audit.warehouse_reconciliation`).

## Payroll of leavers
82 payroll rows point to a version whose `valid_to` is before the period end. All 82 are people who
**left during that month**: their last version ends on the exit date and the final payslip belongs to
that version. This is correct, not an error.
