"""Task 9 (PQ-09) - Reconcile our payroll totals with the answer key.

Compares, month by month:
  * our CLEAN totals (metric layer, after the quality gatekeeper excluded bad rows)
  * our RAW totals   (every row in the warehouse, before any exclusion)
  * the answer key   04_Validation_Vault/unlock_PQ-09_reconciliation_answer_key.csv
on employees paid, gross pay, net pay and employer cost, plus our ledger payroll expense (M19) against the
key's ledger column. Writes:
  dq.payroll_reconciliation       one row per month with every difference and a status
  dq.payroll_excluded_rows        the excluded payroll rows: id, check, reason, month, department (NO amounts)
  dq.payroll_exclusion_effect     money effect of the exclusions per check (totals of 2 rows each, not per person)
The answer key is never committed to Git (.gitignore). If it is missing, the step is skipped with a message.

Run from the repository folder (after the pipeline):   python -m pipeline.reconcile_payroll
"""
import sys

import duckdb

from pipeline.config import DB_PATH, ROOT

KEY = ROOT / "04_Validation_Vault" / "unlock_PQ-09_reconciliation_answer_key.csv"
TOLERANCE = 0.01   # rupees: rounding only


def run(db_path=DB_PATH) -> bool:
    if not KEY.exists():
        print(f"Answer key not found ({KEY.relative_to(ROOT)}). Copy the vault folder from the kit to reconcile.")
        return True     # not a pipeline failure: the key is local-only by design
    con = duckdb.connect(str(db_path))
    con.execute("CREATE SCHEMA IF NOT EXISTS dq")
    con.execute(f"""
        CREATE OR REPLACE TABLE dq.payroll_reconciliation AS
        WITH k AS (SELECT * FROM read_csv_auto('{KEY.as_posix()}', header = true)),
        raw AS (SELECT date_trunc('month', period_end_date)::DATE AS month, COUNT(DISTINCT employee_id) AS employees,
                       SUM(gross_pay) AS gross, SUM(net_pay) AS net, SUM(employer_cost) AS cost
                FROM wh.fact_payroll GROUP BY 1),
        ours AS (SELECT month, employees_paid AS employees, gross_pay AS gross, net_pay AS net, employer_cost AS cost
                 FROM metrics.t09_payroll_company_month),
        led AS (SELECT month, payroll_cost AS ledger_payroll FROM metrics.m19_payroll_pct_of_revenue)
        SELECT k.month,
               k.employees_paid AS key_employees, ours.employees AS our_employees,
               ROUND(k.payroll_gross_pay, 2) AS key_gross, ROUND(ours.gross, 2) AS our_gross, ROUND(raw.gross, 2) AS raw_gross,
               ROUND(k.payroll_net_pay, 2) AS key_net, ROUND(ours.net, 2) AS our_net, ROUND(raw.net, 2) AS raw_net,
               ROUND(k.payroll_employer_cost, 2) AS key_employer_cost, ROUND(ours.cost, 2) AS our_employer_cost,
               ROUND(raw.cost, 2) AS raw_employer_cost,
               ROUND(raw.gross - k.payroll_gross_pay, 2) AS diff_gross_before,
               ROUND(ours.gross - k.payroll_gross_pay, 2) AS diff_gross,
               ROUND(ours.net - k.payroll_net_pay, 2) AS diff_net,
               ROUND(ours.cost - k.payroll_employer_cost, 2) AS diff_employer_cost,
               ours.employees - k.employees_paid AS diff_employees,
               ROUND(k.ledger_salary_related_expense, 2) AS key_ledger_salary, ROUND(led.ledger_payroll, 2) AS our_ledger_salary,
               ROUND(led.ledger_payroll - k.ledger_salary_related_expense, 2) AS diff_ledger,
               CASE WHEN ABS(ours.gross - k.payroll_gross_pay) <= {TOLERANCE}
                     AND ABS(ours.net - k.payroll_net_pay) <= {TOLERANCE}
                     AND ABS(ours.cost - k.payroll_employer_cost) <= {TOLERANCE}
                     AND ours.employees = k.employees_paid THEN 'RECONCILED' ELSE 'DIFFERENCE' END AS payroll_status,
               CASE WHEN ABS(led.ledger_payroll - k.ledger_salary_related_expense) <= {TOLERANCE} THEN 'RECONCILED'
                    ELSE 'DIFFERENCE' END AS ledger_status
        FROM k LEFT JOIN ours USING (month) LEFT JOIN raw USING (month) LEFT JOIN led USING (month)
        ORDER BY k.month""")

    con.execute("""
        CREATE OR REPLACE TABLE dq.payroll_excluded_rows AS
        SELECT x.record_id AS payroll_item_id, x.check_id, x.detail AS reason,
               p.run_id, strftime(p.period_end_date, '%b %Y') AS month, d.department_name
        FROM dq.dq_exceptions x
        JOIN wh.fact_payroll p ON p.payroll_item_id = x.record_id
        LEFT JOIN wh.dim_department d ON d.department_id = p.department_id
        WHERE x.check_id IN ('DQ-C03', 'DQ-C04')
        ORDER BY x.check_id, x.record_id""")
    con.execute("""
        CREATE OR REPLACE TABLE dq.payroll_exclusion_effect AS
        SELECT x.check_id,
               CASE x.check_id WHEN 'DQ-C03' THEN 'Duplicate payroll row (same employee, same run)'
                               ELSE 'Employee id not in dim_employee (orphan)' END AS reason,
               COUNT(*) AS rows_excluded, ROUND(SUM(p.gross_pay), 2) AS gross_removed,
               ROUND(SUM(p.net_pay), 2) AS net_removed, ROUND(SUM(p.employer_cost), 2) AS employer_cost_removed
        FROM dq.dq_exceptions x JOIN wh.fact_payroll p ON p.payroll_item_id = x.record_id
        WHERE x.check_id IN ('DQ-C03', 'DQ-C04') GROUP BY 1, 2 ORDER BY 1""")

    r = con.execute("SELECT * FROM dq.payroll_reconciliation").df()
    print("PAYROLL RECONCILIATION (company, per month)")
    print(r[["month", "key_employees", "our_employees", "diff_gross_before", "diff_gross", "diff_net",
             "diff_employer_cost", "payroll_status", "diff_ledger", "ledger_status"]].to_string(index=False))
    print("\nEXCLUDED ROWS")
    print(con.execute("SELECT * FROM dq.payroll_excluded_rows").df().to_string(index=False))
    print(con.execute("SELECT * FROM dq.payroll_exclusion_effect").df().to_string(index=False))
    ok = (r.payroll_status == "RECONCILED").sum()
    print(f"\nPayroll: {ok} of {len(r)} months reconcile to the answer key after exclusions "
          f"({(r.diff_gross_before.abs() > TOLERANCE).sum()} months differed before).")
    led = r[r.ledger_status != "RECONCILED"]
    for _, x in led.iterrows():
        print(f"Ledger: {x.month:%b %Y} ledger salary expense differs by {x.diff_ledger:,.2f} "
              "(known: DQ-C01 alert, journal entry to be corrected by Finance).")
    con.close()
    return ok == len(r)


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
