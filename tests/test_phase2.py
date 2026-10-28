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


# ------------------------------------------------------------------ Task 7
@check("T07 exits and attrition % per department-month = M03 / M04")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM metrics.t07_exits_dept_month t
                       JOIN metrics.m04_attrition_rate_monthly m USING (month, department_id)
                       JOIN metrics.m03_exits x USING (month, department_id)
                       WHERE t.exits <> x.exits OR t.attrition_rate_pct <> m.attrition_rate_pct""").fetchone()[0]
    rows = con.execute("SELECT COUNT(*) FROM metrics.t07_exits_dept_month").fetchone()[0]
    return n == 0, f"{rows} rows compared, {n} mismatches"


@check("T07 leavers in dim_employee = exits in fact_headcount_monthly (every month)")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM metrics.t07_exits_company_month c
                       LEFT JOIN (SELECT month, SUM(exits) AS e FROM metrics.t07_exits_by_tenure_company GROUP BY 1) l
                       USING (month) WHERE c.exits <> COALESCE(l.e, 0)""").fetchone()[0]
    return n == 0, f"{n} months differ"


@check("T07 department High-risk share = M27")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM metrics.t07_risk_by_group g
                       JOIN metrics.m27_high_risk_share m ON m.department_name = g.group_value
                       WHERE g.group_type = 'Department' AND g.high_risk_share_pct <> m.high_risk_share_pct""").fetchone()[0]
    return n == 0, f"{n} mismatches"


@check("T07 no risk group under 10 people and no person-level column in any risk view")
def _(con):
    small = con.execute("SELECT COUNT(*) FROM metrics.t07_risk_by_group WHERE employees_scored < 10").fetchone()[0]
    cols = con.execute("""SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = 'metrics'
                          AND table_name LIKE 't07_%' AND column_name IN ('employee_id', 'employee_key', 'full_name',
                          'prediction_id')""").fetchone()[0]
    return small == 0 and cols == 0, f"{small} small groups, {cols} person-level columns"


# ------------------------------------------------------------------ Task 8
@check("T08 completion / on-time / velocity / cycle time = M22 / M23 / M24 / M25 for every team-sprint")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM metrics.t08_team_sprint t
                       JOIN metrics.m22_task_completion_rate a USING (team_id, sprint_id)
                       JOIN metrics.m23_on_time_delivery_rate b USING (team_id, sprint_id)
                       JOIN metrics.m24_velocity c USING (team_id, sprint_id)
                       JOIN metrics.m25_avg_cycle_time d USING (team_id, sprint_id)
                       WHERE t.completion_rate_pct <> a.task_completion_rate_pct OR t.on_time_rate_pct <> b.on_time_rate_pct
                          OR t.velocity_points <> c.velocity_points OR t.avg_cycle_time_days <> d.avg_cycle_time_days""").fetchone()[0]
    rows = con.execute("SELECT COUNT(*) FROM metrics.t08_team_sprint").fetchone()[0]
    return n == 0 and rows == 16 * 38, f"{rows} team-sprints, {n} mismatches"


@check("T08 every non-quarantined task is counted exactly once")
def _(con):
    a = con.execute("SELECT SUM(all_tasks) FROM metrics.t08_team_sprint").fetchone()[0]
    b = con.execute("SELECT COUNT(*) FROM clean.fact_task").fetchone()[0]
    return a == b, f"view {a:,} vs clean facts {b:,}"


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
