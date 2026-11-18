"""Task 16 "Think for yourself": what breaks if next month's data has a NEW department?

The test builds a copy of the kit data with one realistic change and runs the WHOLE pipeline and the report on it,
in a temporary folder (your real database and CSV files are never touched):

    On 1 Sep 2026 a new department D11 "Partner Success" is created and 8 people move into it from
    Customer Support (D06). Their dim_employee history gets a new version from 1 Sep, and their September
    payroll points at that new version. Finance has NOT added D11 to the payroll budget or the KPI targets yet
    (this is what really happens in the first month of a re-organisation).

What must stay true:
  1. No row is quarantined just because the department is new (a silent drop would make payroll too small).
  2. Company payroll cost for Sep 2026 is the same in the payroll view and in the budget-vs-actual view.
  3. D11 shows in the department budget table with status 'No budget' instead of disappearing.
  4. Company payroll cost for Sep 2026 is unchanged by the move (people moved, nobody was added).
  5. build_report.py makes the September pack, and D11 is in it.

Run from the repository folder:   python -m tests.test_new_department
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb
import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
MONTH = "2026-09"
NEW_DEPT, OLD_DEPT, MOVERS = "D11", "D06", 8


def make_data(csv_out: Path) -> list:
    shutil.copytree(ROOT / "03_Data" / "csv", csv_out)

    dept = pd.read_csv(csv_out / "dim_department.csv", dtype=str)
    dept.loc[len(dept)] = [NEW_DEPT, "Partner Success", "CC-1100", "Partner onboarding and success", "N"]
    dept.to_csv(csv_out / "dim_department.csv", index=False)

    emp = pd.read_csv(csv_out / "dim_employee.csv", dtype=str)
    pay = pd.read_csv(csv_out / "fact_payroll.csv", dtype=str)
    paid_sep = set(pay.loc[(pay.period_end_date == "2026-09-30") & (pay.department_id == OLD_DEPT), "employee_id"])
    current = emp[(emp.is_current == "Y") & (emp.department_id == OLD_DEPT) & (emp.employment_status == "Active")
                  & (emp.employee_id.isin(paid_sep)) & (emp.valid_from < "2026-09-01")]
    movers = current.head(MOVERS)
    next_key = int(emp.employee_key.astype(int).max()) + 1
    new_rows, key_map = [], {}
    for idx, row in movers.iterrows():
        emp.loc[idx, ["valid_to", "is_current"]] = ["2026-08-31", "N"]          # close the old version
        new = row.copy()
        new[["employee_key", "department_id", "valid_from", "valid_to", "is_current", "change_reason"]] = \
            [str(next_key), NEW_DEPT, "2026-09-01", "9999-12-31", "Y", "Department Transfer"]
        key_map[row.employee_id] = str(next_key)
        new_rows.append(new)
        next_key += 1
    emp = pd.concat([emp, pd.DataFrame(new_rows)], ignore_index=True)
    emp.to_csv(csv_out / "dim_employee.csv", index=False)

    sep = (pay.period_end_date == "2026-09-30") & pay.employee_id.isin(key_map)
    pay.loc[sep, "department_id"] = NEW_DEPT
    pay.loc[sep, "employee_key"] = pay.loc[sep, "employee_id"].map(key_map)
    pay.to_csv(csv_out / "fact_payroll.csv", index=False)
    return sorted(key_map)


def run(cmd, env):
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pulseiq_newdept_"))
    movers = make_data(tmp / "csv")
    print(f"Test data: {NEW_DEPT} 'Partner Success' created on 1 Sep 2026, {len(movers)} people moved from {OLD_DEPT}.")
    print(f"Temporary folder: {tmp}\n")

    base = duckdb.connect(str(ROOT / "pulseiq.duckdb"), read_only=True) if (ROOT / "pulseiq.duckdb").exists() else None
    base_cost = None
    if base is not None:
        base_cost = base.execute("SELECT employer_cost FROM metrics.t09_payroll_company_month WHERE month = DATE '2026-09-01'").fetchone()[0]
        base.close()

    env = dict(os.environ, PULSEIQ_CSV_DIR=str(tmp / "csv"), PULSEIQ_DB=str(tmp / "test.duckdb"),
               PULSEIQ_REPORTS_DIR=str(tmp / "reports"))
    code, out = run([sys.executable, "run_pipeline.py"], env)
    if code != 0:
        print(out[-3000:])
        print("FAIL: the pipeline stopped on the new-department data.")
        return 1

    con = duckdb.connect(str(tmp / "test.duckdb"), read_only=True)
    results = []

    q = con.execute("""SELECT table_name, rows_quarantined FROM audit.etl_load_summary
                       WHERE run_id = (SELECT MAX(run_id) FROM audit.etl_load_summary)
                         AND table_name IN ('dim_department', 'dim_employee', 'fact_payroll')""").df()
    reasons = []
    for t in ["dim_department", "dim_employee", "fact_payroll"]:
        reasons += [r[0] for r in con.execute(
            f"SELECT quarantine_reason FROM quarantine.{t} WHERE CAST(department_id AS VARCHAR) = '{NEW_DEPT}'").fetchall()]
    results.append(("No row quarantined because the department is new", len(reasons) == 0,
                    f"{len(reasons)} D11 rows quarantined" + (f" ({reasons[0]})" if reasons else "")))

    pay_cost = con.execute("SELECT employer_cost FROM metrics.t09_payroll_company_month WHERE month = DATE '2026-09-01'").fetchone()[0]
    bud_cost = con.execute("SELECT actual FROM metrics.t10_budget_vs_actual_company WHERE month = DATE '2026-09-01'").fetchone()[0]
    results.append(("Payroll view and budget view agree on company cost", abs(pay_cost - bud_cost) < 1,
                    f"payroll {pay_cost:,.0f} vs budget view {bud_cost:,.0f}"))

    row = con.execute(f"""SELECT status, budget, actual FROM metrics.t10_budget_vs_actual
                          WHERE month = DATE '2026-09-01' AND department_id = '{NEW_DEPT}'""").fetchone()
    results.append(("D11 in the budget table with status 'No budget'", row is not None and row[0] == "No budget",
                    f"row found: {row}" if row else "D11 is missing from metrics.t10_budget_vs_actual"))

    if base_cost is not None:
        results.append(("Company cost unchanged by the move", abs(pay_cost - base_cost) < 1,
                        f"before {base_cost:,.0f}, after {pay_cost:,.0f}"))
    con.close()

    code, out = run([sys.executable, "build_report.py", "--month", MONTH], env)
    xlsx = tmp / "reports" / f"PulseIQ_Monthly_Pack_{MONTH}.xlsx"
    found = False
    if code == 0 and xlsx.exists():
        ws = load_workbook(xlsx, read_only=True)["3 Payroll vs budget"]
        found = any(c == "Partner Success" for r in ws.iter_rows(values_only=True) for c in r)
    results.append(("build_report.py makes the pack and D11 is in it", code == 0 and found,
                    "pack built" if code == 0 else out[-400:]))

    print("RESULTS")
    for name, ok, detail in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name:<55} {detail}")
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed} of {len(results)} checks passed.")
    if passed == len(results):
        shutil.rmtree(tmp)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
