"""Task 2 (PQ-02) - Build the star-schema warehouse (schema wh) from the clean staging tables.

    * Dimensions and facts get PRIMARY KEYs (the database refuses duplicates from now on).
    * Facts join to dim_employee through employee_key, the surrogate key of ONE version of a person
      (slowly changing dimension type 2), so history is respected.
    * fact_task and fact_anomaly arrive with only employee_id; we look up the employee_key that was
      valid on the task due date / anomaly month ("point-in-time lookup" with an ASOF join).
    * Orphan check: fact rows whose key has no matching dimension row  -> audit.orphan_check
    * Reconciliation: every warehouse table has exactly the rows that passed Task 1 -> audit.warehouse_reconciliation

Run from the repository folder (after the ETL):   python -m pipeline.warehouse
"""
import sys

import duckdb

from pipeline.config import DB_PATH

# (table, primary key columns)
DIMENSIONS = {
    "dim_date": ["date_key"],
    "dim_employee": ["employee_key"],
    "dim_department": ["department_id"],
    "dim_role": ["role_id"],
    "dim_location": ["work_location"],
    "dim_leave_type": ["leave_type_code"],
    "dim_account": ["account_code"],
    "dim_client": ["client_id"],
    "dim_vendor": ["vendor_id"],
    "dim_team": ["team_id"],
    "dim_sprint": ["sprint_id"],
}
FACTS = {
    "fact_payroll": ["payroll_item_id"],
    "fact_attendance_monthly": ["attendance_fact_id"],
    "fact_leave": ["leave_request_id"],
    "fact_headcount_monthly": ["date_key", "department_id"],
    "fact_ledger": ["line_id"],
    "fact_invoice": ["invoice_id"],
    "fact_invoice_payment": ["payment_id"],
    "fact_expense": ["expense_id"],
    "fact_task": ["task_id"],
    "fact_anomaly": ["result_id"],
    "fact_attrition_risk": ["prediction_id"],
    "fact_forecast": ["forecast_id"],
    "budget_payroll_dept_month": ["department_id", "month"],
    "kpi_targets": ["month", "department_id"],
}

# Facts that only carry employee_id get an employee_key: the version valid on this date.
POINT_IN_TIME = {
    "fact_task": ("assignee_employee_id", "f.due_date", "assignee_employee_key"),
    "fact_anomaly": ("employee_id", "last_day(f.period)", "employee_key"),
}

# Every foreign key in the star: (fact, fact column, dimension, dimension column)
RELATIONSHIPS = [
    ("fact_payroll", "employee_key", "dim_employee", "employee_key"),
    ("fact_payroll", "employee_id", "dim_employee", "employee_id"),
    ("fact_payroll", "date_key", "dim_date", "date_key"),
    ("fact_payroll", "department_id", "dim_department", "department_id"),
    ("fact_payroll", "role_id", "dim_role", "role_id"),
    ("fact_attendance_monthly", "employee_key", "dim_employee", "employee_key"),
    ("fact_attendance_monthly", "date_key", "dim_date", "date_key"),
    ("fact_attendance_monthly", "department_id", "dim_department", "department_id"),
    ("fact_leave", "employee_key", "dim_employee", "employee_key"),
    ("fact_leave", "leave_type_code", "dim_leave_type", "leave_type_code"),
    ("fact_leave", "start_date_key", "dim_date", "date_key"),
    ("fact_leave", "end_date_key", "dim_date", "date_key"),
    ("fact_headcount_monthly", "department_id", "dim_department", "department_id"),
    ("fact_headcount_monthly", "date_key", "dim_date", "date_key"),
    ("fact_ledger", "account_code", "dim_account", "account_code"),
    ("fact_ledger", "cost_center_department_id", "dim_department", "department_id"),
    ("fact_ledger", "date_key", "dim_date", "date_key"),
    ("fact_invoice", "client_id", "dim_client", "client_id"),
    ("fact_invoice", "service_line_account", "dim_account", "account_code"),
    ("fact_invoice", "invoice_date_key", "dim_date", "date_key"),
    ("fact_invoice_payment", "invoice_id", "fact_invoice", "invoice_id"),
    ("fact_invoice_payment", "payment_date_key", "dim_date", "date_key"),
    ("fact_expense", "vendor_id", "dim_vendor", "vendor_id"),
    ("fact_expense", "category_account", "dim_account", "account_code"),
    ("fact_expense", "department_id", "dim_department", "department_id"),
    ("fact_expense", "expense_date_key", "dim_date", "date_key"),
    ("fact_task", "team_id", "dim_team", "team_id"),
    ("fact_task", "sprint_id", "dim_sprint", "sprint_id"),
    ("fact_task", "assignee_employee_key", "dim_employee", "employee_key"),
    ("fact_anomaly", "employee_key", "dim_employee", "employee_key"),
    ("fact_anomaly", "period_key", "dim_date", "date_key"),
    ("fact_attrition_risk", "employee_key", "dim_employee", "employee_key"),
    ("fact_attrition_risk", "department_id", "dim_department", "department_id"),
    ("fact_attrition_risk", "as_of_date_key", "dim_date", "date_key"),
    ("fact_forecast", "department_id", "dim_department", "department_id"),
    ("fact_forecast", "forecast_month_key", "dim_date", "date_key"),
    ("budget_payroll_dept_month", "department_id", "dim_department", "department_id"),
    ("kpi_targets", "department_id", "dim_department", "department_id"),
]

# Orphans we have investigated. Anything not listed here is reported as UNEXPLAINED.
EXPLAINED = {
    ("fact_payroll", "employee_key"): "Planted problem: 2 payroll rows (EMP-9001, EMP-9002) carry employee_key -1 and "
                                      "an employee_id that is not in dim_employee. Kept here, flagged by DQ-C04 and "
                                      "excluded from every metric.",
    ("fact_payroll", "employee_id"): "Same 2 planted rows as above (EMP-9001, EMP-9002). Excluded from metrics via DQ-C04.",
    ("fact_forecast", "department_id"): "Company-level forecasts use department_id = 'ALL' by contract. Not a real "
                                        "department, so no dimension row is expected.",
    ("fact_forecast", "forecast_month_key"): "Forecasts for Jan-Mar 2027 lie after the end of dim_date (calendar covers "
                                             "2020-2026). Join forecasts on forecast_month instead; extend dim_date later.",
}


def build(con):
    con.execute("CREATE SCHEMA IF NOT EXISTS wh")
    con.execute("CREATE SCHEMA IF NOT EXISTS audit")

    for table, pk in {**DIMENSIONS, **FACTS}.items():
        if table in POINT_IN_TIME:
            id_col, at_date, key_col = POINT_IN_TIME[table]
            # ASOF join: for each row take the latest employee version that started on or before the date
            con.execute(f"""
                CREATE OR REPLACE TABLE wh.{table} AS
                SELECT f.*, d.employee_key AS {key_col}
                FROM staging.{table} f
                ASOF LEFT JOIN staging.dim_employee d
                  ON f.{id_col} = d.employee_id AND {at_date} >= d.valid_from
            """)
        else:
            con.execute(f"CREATE OR REPLACE TABLE wh.{table} AS SELECT * FROM staging.{table}")
        con.execute(f"ALTER TABLE wh.{table} ADD PRIMARY KEY ({', '.join(pk)})")


def orphan_check(con):
    con.execute("""CREATE OR REPLACE TABLE audit.orphan_check (
                     fact_table VARCHAR, fact_column VARCHAR, dimension VARCHAR, orphan_rows BIGINT,
                     example_values VARCHAR, status VARCHAR, explanation VARCHAR)""")
    for fact, fcol, dim, dcol in RELATIONSHIPS:
        n, examples = con.execute(f"""
            SELECT COUNT(*), string_agg(DISTINCT CAST(f.{fcol} AS VARCHAR), ', ')
            FROM wh.{fact} f LEFT JOIN wh.{dim} d ON f.{fcol} = d.{dcol}
            WHERE f.{fcol} IS NOT NULL AND d.{dcol} IS NULL""").fetchone()
        if n == 0:
            status, why = "OK", ""
        elif (fact, fcol) in EXPLAINED:
            status, why = "EXPLAINED", EXPLAINED[(fact, fcol)]
        else:
            status, why = "UNEXPLAINED", "Investigate!"
        con.execute("INSERT INTO audit.orphan_check VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [fact, fcol, dim, n, (examples or "")[:120], status, why])


def reconcile(con):
    con.execute("""CREATE OR REPLACE TABLE audit.warehouse_reconciliation AS
        SELECT s.table_name, s.rows_passed AS rows_passed_task1, w.estimated_size AS rows_in_warehouse
        FROM audit.etl_load_summary s
        JOIN duckdb_tables() w ON w.schema_name = 'wh' AND w.table_name = s.table_name""")
    # estimated_size is a fast estimate; replace it with an exact COUNT(*) per table
    for (t,) in con.execute("SELECT table_name FROM audit.warehouse_reconciliation").fetchall():
        n = con.execute(f"SELECT COUNT(*) FROM wh.{t}").fetchone()[0]
        con.execute("UPDATE audit.warehouse_reconciliation SET rows_in_warehouse = ? WHERE table_name = ?", [n, t])
    con.execute("ALTER TABLE audit.warehouse_reconciliation ADD COLUMN matches BOOLEAN")
    con.execute("UPDATE audit.warehouse_reconciliation SET matches = (rows_passed_task1 = rows_in_warehouse)")


def run(db_path=DB_PATH) -> bool:
    con = duckdb.connect(str(db_path))
    build(con)
    orphan_check(con)
    reconcile(con)

    print("ORPHAN CHECK (fact rows whose key has no dimension row)")
    print(con.execute("""SELECT fact_table, fact_column, dimension, orphan_rows, status
                         FROM audit.orphan_check WHERE orphan_rows > 0 ORDER BY 1, 2""").df().to_string(index=False))
    total_links, unexplained = con.execute(
        "SELECT COUNT(*), COUNT(*) FILTER (status = 'UNEXPLAINED') FROM audit.orphan_check").fetchone()
    print(f"\n{total_links} relationships checked, {unexplained} unexplained orphan sets.\n")

    print("ROW-COUNT RECONCILIATION (warehouse vs rows that passed Task 1)")
    print(con.execute("SELECT * FROM audit.warehouse_reconciliation ORDER BY table_name").df().to_string(index=False))
    mismatches = con.execute("SELECT COUNT(*) FROM audit.warehouse_reconciliation WHERE NOT matches").fetchone()[0]
    print(f"\n{mismatches} tables do not reconcile.")
    con.close()
    return unexplained == 0 and mismatches == 0


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
