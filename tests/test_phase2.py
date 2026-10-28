"""Phase 2 - checks that the new task views agree with the governed metrics and with the raw facts.

Run from the repository folder (after run_pipeline.py):   python -m tests.test_phase2
Each check re-calculates a number a second way (from wh/clean tables, not from the view) and compares.
"""
import sys

import duckdb

from pipeline.config import DB_PATH

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


# ------------------------------------------------------------------ Task 6
@check("T06 department attendance rate = M13 for every department-month")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM metrics.t06_attendance_dept_month a
                       FULL JOIN metrics.m13_attendance_rate m USING (month, department_id)
                       WHERE a.attendance_rate IS DISTINCT FROM m.attendance_rate""").fetchone()[0]
    return n == 0, f"{n} mismatches"


@check("T06 company scheduled days = all clean attendance rows")
def _(con):
    a = con.execute("SELECT SUM(scheduled_days) FROM metrics.t06_attendance_company_month").fetchone()[0]
    b = con.execute("SELECT SUM(scheduled_days) FROM clean.fact_attendance_monthly").fetchone()[0]
    return a == b, f"view {a:,.0f} vs facts {b:,.0f}"


@check("T06 company attendance = shown departments + hidden small departments")
def _(con):
    a = con.execute("SELECT SUM(present_days) FROM metrics.t06_attendance_company_month").fetchone()[0]
    shown = con.execute("SELECT SUM(present_days) FROM metrics.t06_attendance_dept_month").fetchone()[0]
    hidden = con.execute("""SELECT SUM(present_days) FROM clean.t06_attendance_dept_month
                            WHERE employees < 5""").fetchone()[0] or 0
    return abs(a - shown - hidden) < 1e-6, f"{a:,.0f} = {shown:,.0f} shown + {hidden:,.0f} hidden"


@check("T06 approved leave days by type add up to fact_leave working days")
def _(con):
    a = con.execute("SELECT SUM(leave_days) FROM metrics.t06_leave_days_by_type_company").fetchone()[0]
    b = con.execute("""SELECT COUNT(*) FROM wh.fact_leave l JOIN wh.dim_date d
                       ON d.date BETWEEN LEAST(l.start_date, l.end_date) AND GREATEST(l.start_date, l.end_date)
                       AND d.is_working_day = 'Y'
                       WHERE l.status = 'Approved' AND d.date BETWEEN '2025-04-01' AND '2026-09-30'""").fetchone()[0]
    return a == b, f"view {a:,} vs facts {b:,}"


@check("T06 no department-month under 5 people is shown")
def _(con):
    n = con.execute("SELECT COUNT(*) FROM metrics.t06_attendance_dept_month WHERE employees < 5").fetchone()[0]
    return n == 0, f"{n} small groups"


def main() -> int:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    ok = 0
    for name, fn in CHECKS:
        passed, detail = fn(con)
        ok += passed
        print(f"{'PASS' if passed else 'FAIL'}  {name}  ({detail})")
    print(f"\n{ok} of {len(CHECKS)} Phase 2 checks passed.")
    return 0 if ok == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
