"""Task 10 - verify budget variance for 3 department-months by hand, from the raw CSV exports.

  actual    = SUM(employer_cost) of the department's payroll rows that month (department via employee_key in
              dim_employee), leaving out duplicate rows (same employee twice in one run) and unknown employee ids
  variance  = actual - budget   (positive = overspend)
  variance% = variance / budget x 100

Run from the repository folder (after run_pipeline.py):   python -m tests.hand_checks_budget
"""
import sys

import duckdb
import pandas as pd

from pipeline.config import CSV_DIR, DB_PATH

CASES = [("D04", "2025-05-01"), ("D03", "2026-06-01"), ("D01", "2026-02-01")]

pay = pd.read_csv(CSV_DIR / "fact_payroll.csv").sort_values("payroll_item_id")
emp = pd.read_csv(CSV_DIR / "dim_employee.csv")
bud = pd.read_csv(CSV_DIR / "budget_payroll_dept_month.csv")
pay = pay[pay.employee_id.isin(emp.employee_id)]                         # unknown employee ids out
pay = pay[~pay.duplicated(["employee_id", "run_id"], keep="first")]      # second copy of a payslip out
pay = pay.merge(emp[["employee_key", "department_id"]].rename(columns={"department_id": "dept"}), on="employee_key")
pay["month"] = pd.to_datetime(pay.period_end_date).dt.to_period("M").dt.to_timestamp().dt.strftime("%Y-%m-%d")


def main() -> int:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    ok = 0
    print(f"{'Department-month':<28}{'budget':>14}{'actual':>16}{'variance':>14}{'var %':>8}  status   view")
    for dept, month in CASES:
        rows = pay[(pay.dept == dept) & (pay.month == month)]
        actual = round(rows.employer_cost.sum(), 2)
        budget = float(bud[(bud.department_id == dept) & (bud.month == month)].budget_payroll_cost.iloc[0])
        var = round(actual - budget, 2)
        pct = round(100 * var / budget, 2)
        status = "Green" if actual <= budget else ("Amber" if actual <= budget * 1.02 else "Red")
        v = con.execute("""SELECT department_name, actual, variance, variance_pct, status FROM metrics.t10_budget_vs_actual
                           WHERE department_id = ? AND month = ?""", [dept, month]).fetchone()
        same = abs(v[1] - actual) < 0.01 and abs(v[2] - var) < 0.01 and abs(v[3] - pct) < 0.006 and v[4] == status
        ok += same
        print(f"{v[0] + ', ' + month[:7]:<28}{budget:>14,.0f}{actual:>16,.2f}{var:>+14,.2f}{pct:>+8.2f}  {status:<7}  "
              f"{'equal' if same else 'DIFFERENT'}  ({len(rows)} payslips)")
    print(f"\n{ok} of {len(CASES)} department-months equal metrics.t10_budget_vs_actual.")
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
