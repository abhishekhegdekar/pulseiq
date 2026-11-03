"""Task 13 (PQ-13) - Compare our department x month table with the reference summary, column by column.

Reference: 04_Validation_Vault/unlock_PQ-13*.csv (git-ignored, opened only after our own table was built).
Each reference column is compared at the reference's own rounding: if it holds 2 decimals, we compare to 2 decimals.
Writes:
  dq.dept_reference_summary      one row per column: rows matching, rows different, totals, status
  dq.dept_reference_differences  one row per difference (groups under 5 people paid are not listed, privacy)
A difference counts as explained only if it equals, exactly, the quarantined tasks of that department and month.

Run from the repository folder (after the pipeline):   python -m pipeline.reconcile_dept
"""
import sys

import duckdb
import pandas as pd

from pipeline.config import DB_PATH, ROOT

VAULT = ROOT / "04_Validation_Vault"
DOC = ROOT / "docs" / "department_reconciliation.md"

# reference column -> SQL expression over clean.t13_dept_month
FIELDS = {
    "employer_cost": "employer_cost", "gross_pay": "gross_pay", "overtime_pay": "overtime_pay",
    "employees_paid": "employees_paid", "overtime_hours": "overtime_hours", "late_arrivals": "late_arrivals",
    "attendance_rate": "(present_days + 0.5 * half_days_unpaid) / NULLIF(scheduled_days, 0)",
    "headcount_end": "headcount_end", "hires": "hires", "exits": "exits",
    "attrition_rate_monthly_pct": "100.0 * exits / NULLIF(headcount_start, 0)",
    "tasks": "tasks", "tasks_done": "tasks_done", "story_points_done": "story_points_done",
    "task_completion_rate_pct": "100.0 * tasks_done / NULLIF(tasks, 0)",
    "cost_per_head": "employer_cost / NULLIF(employees_paid, 0)",
    "overtime_share_pct": "100.0 * overtime_pay / NULLIF(employer_cost, 0)",
}

# The contract keeps the 20 bad tasks out of clean data, but the reference still counts them. So a task gap is accepted
# only if it equals, exactly, the quarantined tasks of that department and sprint-start month.
QUARANTINED = """
    SELECT date_trunc('month', s.start_date)::DATE AS month, tm.department_id, COUNT(*) AS tasks,
           COUNT(*) FILTER (q.status = 'Done') AS tasks_done,
           SUM(q.story_points) FILTER (q.status = 'Done') AS story_points_done
    FROM quarantine.fact_task q JOIN wh.dim_team tm USING (team_id) JOIN wh.dim_sprint s USING (sprint_id)
    WHERE q.status <> 'Cancelled' GROUP BY 1, 2"""


def why(field, row, quarantined, tol):
    """Return the explanation for one differing cell, or None if the quarantined tasks do not account for it."""
    q = quarantined.get((row.month, row.department_id))
    if q is None:
        return None
    ours = lambda f: 0.0 if pd.isna(row[f"{f}_our"]) else float(row[f"{f}_our"])
    if field in ("tasks", "tasks_done", "story_points_done"):
        fits = abs(ours(field) + q[field] - float(row[f"{field}_ref"])) <= tol
    elif field == "task_completion_rate_pct":
        fits = abs(100.0 * (ours("tasks_done") + q["tasks_done"]) / (ours("tasks") + q["tasks"]) - float(row[f"{field}_ref"])) <= tol
    else:
        return None
    return f"Reference still counts {q['tasks']} quarantined task(s), {q['story_points_done']:.0f} points" if fits else None


def decimals(series) -> int:
    text = series.dropna().map(lambda x: repr(float(x)))
    return int(text.map(lambda x: len(x.split(".")[1].rstrip("0"))).max() or 0)


def run(db_path=DB_PATH) -> bool:
    con = duckdb.connect(str(db_path))
    con.execute("CREATE SCHEMA IF NOT EXISTS dq")
    con.execute("""CREATE OR REPLACE TABLE dq.dept_reference_summary (sort_order INTEGER, field VARCHAR, rows_compared INTEGER,
                   rows_matching INTEGER, rows_different INTEGER, our_total DOUBLE, reference_total DOUBLE, status VARCHAR)""")
    con.execute("""CREATE OR REPLACE TABLE dq.dept_reference_differences (month DATE, department_name VARCHAR, field VARCHAR,
                   ours DOUBLE, reference DOUBLE, difference DOUBLE, explanation VARCHAR)""")
    found = sorted(VAULT.glob("unlock_PQ-13*.csv"))
    if not found:
        print("Reference file not found (04_Validation_Vault/unlock_PQ-13*.csv). Copy the vault folder from the kit to compare.")
        con.close()
        return True     # not a pipeline failure: the file is local-only by design
    ref = pd.read_csv(found[0], parse_dates=["month"])
    ours = con.execute("SELECT month, department_id, employees_paid AS _paid, " +
                       ", ".join(f"{sql} AS {name}" for name, sql in FIELDS.items()) + " FROM clean.t13_dept_month").df()
    ours["month"] = pd.to_datetime(ours.month)
    names = dict(con.execute("SELECT department_id, department_name FROM wh.dim_department").fetchall())
    q = con.execute(QUARANTINED).df()
    q["month"] = pd.to_datetime(q.month)
    quarantined = {(r.month, r.department_id): r for _, r in q.iterrows()}
    both = ref.merge(ours, on=["month", "department_id"], how="outer", suffixes=("_ref", "_our"), indicator=True)
    print(f"Rows: reference {len(ref)}, ours {len(ours)}, matched on month and department {(both._merge == 'both').sum()}")

    fine = 0
    for order, field in enumerate(FIELDS, 1):
        if field not in ref.columns:
            print(f"  {field}: not in the reference file")
            continue
        a, b = pd.to_numeric(both[f"{field}_our"]), pd.to_numeric(both[f"{field}_ref"])
        tol = 0.51 * 10 ** -decimals(b)
        same = (a.isna() & b.isna()) | ((a - b).abs() <= tol) | (a.isna() & (b == 0)) | (b.isna() & (a == 0))
        differ = both[~same]
        explained = all(why(field, r, quarantined, tol) for _, r in differ.iterrows())
        status = "MATCH" if differ.empty else "EXPLAINED" if explained else "DIFFERENCE"
        fine += differ.empty
        con.execute("INSERT INTO dq.dept_reference_summary VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [order, field, len(both), int(same.sum()), len(differ), float(a.sum()), float(b.sum()), status])
        for _, r in differ[pd.to_numeric(differ._paid) >= 5].iterrows():
            o, x = r[f"{field}_our"], r[f"{field}_ref"]
            con.execute("INSERT INTO dq.dept_reference_differences VALUES (?, ?, ?, ?, ?, ?, ?)",
                        [r.month.date(), names.get(r.department_id), field, None if pd.isna(o) else float(o),
                         None if pd.isna(x) else float(x), None if pd.isna(o) or pd.isna(x) else float(o - x),
                         why(field, r, quarantined, tol)])
        print(f"  {field:<30}{int(same.sum()):>4} of {len(both)} rows match  ({status})")
    print(f"\nDepartment table: {fine} of {len(FIELDS)} columns match the reference on every row.")
    print(con.execute("""SELECT field, month, department_name, ours, reference, difference, explanation IS NOT NULL AS explained
                         FROM dq.dept_reference_differences ORDER BY field, month LIMIT 40""").df().to_string(index=False))
    write_doc(con)
    con.close()
    return True


def write_doc(con):
    """Keep the comparison as a document. Totals and differences only, never the reference file itself."""
    s = con.execute("SELECT * FROM dq.dept_reference_summary ORDER BY sort_order").df()
    d = con.execute("SELECT * FROM dq.dept_reference_differences ORDER BY field, month").df()
    same = int((s.rows_different == 0).sum())
    open_items = int((s.status == "DIFFERENCE").sum())
    lines = ["# Task 13 - Department table vs the reference summary", "",
             "**Join order:** headcount is the spine (one row per department and month). Payroll, attendance, leave and tasks are each "
             "summed to that grain first, then LEFT JOINed on month and department, so no row can multiply. "
             "`tests/test_phase3.py` proves 198 rows (11 x 18) and equal totals before and after the join.", "",
             f"**Result: {same} of {len(s)} columns match the reference on every department-month; "
             f"{len(s) - same - open_items} explained, {open_items} unexplained.** "
             "Written by `python -m pipeline.reconcile_dept`.", "",
             "| Column | Rows compared | Rows matching | Rows different | Our total | Reference total | Status |",
             "|---|---:|---:|---:|---:|---:|---|"]
    for x in s.itertuples():
        lines.append(f"| {x.field} | {x.rows_compared} | {x.rows_matching} | {x.rows_different} | {x.our_total:,.2f} | "
                     f"{x.reference_total:,.2f} | {x.status} |")
    lines += ["", "## Differences that remain", ""]
    if d.empty:
        lines.append("None." if same == len(s) else "Only in groups under 5 people, so not listed here (privacy).")
    else:
        lines += ["| Column | Month | Department | Ours | Reference | Difference | Why |", "|---|---|---|---:|---:|---:|---|"]
        for x in d.itertuples():
            lines.append(f"| {x.field} | {x.month:%b %Y} | {x.department_name} | {x.ours} | {x.reference} | {x.difference} | {x.explanation or 'Investigate'} |")
    DOC.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
