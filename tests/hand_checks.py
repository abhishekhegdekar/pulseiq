"""Task 4 - hand-check 5 metrics.

For each metric this prints the RAW ingredients (straight from the warehouse, not from the metric view),
so you can redo the sum on a calculator, and then the value the metric view returns.
Write both numbers into docs/metric_hand_checks.md.

Run from the repository folder:   python -m tests.hand_checks
"""
import sys

import duckdb

from pipeline.config import DB_PATH

MONTH = "2026-09-01"


def main() -> int:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    one = lambda sql: con.execute(sql).fetchone()
    results = []

    # 1. M01 Headcount - Engineering (D01), Sep 2026
    hs, hi, ex, ti, to, he = one(f"""SELECT headcount_start, hires, exits, transfers_in, transfers_out, headcount_end
        FROM wh.fact_headcount_monthly WHERE department_id = 'D01' AND month_start_date = '{MONTH}'""")
    view = one(f"SELECT headcount FROM metrics.m01_headcount WHERE department_id = 'D01' AND month = '{MONTH}'")[0]
    print(f"1. M01 Headcount, Engineering, Sep 2026\n   start {hs} + hires {hi} - exits {ex} + transfers in {ti} "
          f"- transfers out {to} = {hs + hi - ex + ti - to}   (file says {he})\n   view: {view}\n")
    results.append(hs + hi - ex + ti - to == view)

    # 2. M04 Attrition rate (monthly) - Engineering, Sep 2026
    hand = round(100 * ex / hs, 2)
    view = one(f"SELECT attrition_rate_pct FROM metrics.m04_attrition_rate_monthly WHERE department_id = 'D01' AND month = '{MONTH}'")[0]
    print(f"2. M04 Attrition rate, Engineering, Sep 2026\n   exits {ex} / headcount at start {hs} x 100 = {hand}%\n   view: {view}%\n")
    results.append(hand == view)

    # 3. M10 Cost per head - Legal & Compliance (D10), Sep 2026: every payslip listed
    rows = con.execute(f"""SELECT p.payroll_item_id, p.employer_cost FROM wh.fact_payroll p
        JOIN wh.dim_employee e ON e.employee_key = p.employee_key
        WHERE e.department_id = 'D10' AND p.period_end_date = '2026-09-30'
          AND p.payroll_item_id NOT LIKE 'PI-X%' ORDER BY 1""").fetchall()
    total = round(sum(r[1] for r in rows), 2)
    hand = round(total / len(rows), 2)
    view = one(f"SELECT cost_per_head FROM metrics.m10_cost_per_head WHERE department_id = 'D10' AND month = '{MONTH}'")[0]
    print(f"3. M10 Cost per head, Legal & Compliance, Sep 2026  ({len(rows)} payslips)")
    for pid, cost in rows:
        print(f"     {pid}  {cost:>12,.2f}")
    print(f"   total {total:,.2f} / {len(rows)} people = {hand:,.2f}\n   view: {view:,.2f}\n")
    results.append(abs(hand - view) < 0.01)

    # 4. M13 Attendance rate - Human Resources (D07), Sep 2026
    p, h, s = one(f"""SELECT SUM(present_days), SUM(half_days_unpaid), SUM(scheduled_days) FROM wh.fact_attendance_monthly a
        JOIN wh.dim_employee e ON e.employee_key = a.employee_key
        WHERE e.department_id = 'D07' AND a.period_end_date = '2026-09-30' AND a.attendance_fact_id NOT LIKE 'FA-X%'""")
    hand = round((p + 0.5 * h) / s, 4)
    view = one(f"SELECT attendance_rate FROM metrics.m13_attendance_rate WHERE department_id = 'D07' AND month = '{MONTH}'")[0]
    print(f"4. M13 Attendance rate, Human Resources, Sep 2026\n   (present {p} + 0.5 x half days {h}) / scheduled {s} = {hand}\n   view: {view}\n")
    results.append(abs(hand - view) < 0.0001)

    # 5. M22 Task completion rate - team T01, sprint SP-01
    done, planned = one("""SELECT COUNT(*) FILTER (status = 'Done'), COUNT(*) FILTER (status <> 'Cancelled')
        FROM wh.fact_task WHERE team_id = 'T01' AND sprint_id = 'SP-01'""")
    hand = round(100 * done / planned, 2)
    view = one("SELECT task_completion_rate_pct FROM metrics.m22_task_completion_rate WHERE team_id = 'T01' AND sprint_id = 'SP-01'")[0]
    print(f"5. M22 Task completion rate, team T01, sprint SP-01\n   done {done} / planned (not cancelled) {planned} x 100 = {hand}%\n   view: {view}%\n")
    results.append(hand == view)

    con.close()
    print(f"{sum(results)} of 5 hand checks equal the metric view.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
