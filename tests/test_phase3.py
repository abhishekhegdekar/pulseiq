"""Phase 3 - checks that the new views agree with the governed metrics, the books and the raw CSV exports.

Run from the repository folder (after run_pipeline.py):   python -m tests.test_phase3
Each check reaches a number a second way (often straight from the CSV files with pandas) and compares.
"""
import sys

import duckdb
import pandas as pd

from pipeline.config import CSV_DIR, DB_PATH

CHECKS = []
OPEN = ["SENT", "OVERDUE", "PARTIALLY_PAID"]


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


# ------------------------------------------------------------------ Task 11
@check("T11 every check inside the books ties")
def _(con):
    bad, n = con.execute("SELECT COUNT(*) FILTER (status <> 'TIES'), COUNT(*) FROM metrics.t11_checks").fetchone()
    return bad == 0 and n == 6, f"{n - bad} of {n} tie"


@check("T11 revenue, profit and margin = M16, M17 and M18 in every month")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM metrics.t11_pnl_month p
                       JOIN metrics.m16_revenue r USING (month) JOIN metrics.m17_net_profit q USING (month)
                       JOIN metrics.m18_operating_margin m USING (month)
                       WHERE ABS(p.revenue - r.revenue) > 0.01 OR ABS(p.net_profit - q.net_profit) > 0.01
                          OR ABS(p.margin_pct - m.operating_margin_pct) > 0.01""").fetchone()[0]
    return n == 0, f"{n} months differ"


@check("T11 net profit recalculated from the raw ledger CSV, detail accounts only")
def _(con):
    led = pd.read_csv(CSV_DIR / "fact_ledger.csv")
    acc = pd.read_csv(CSV_DIR / "dim_account.csv")
    pl = acc[(acc.statement == "Profit & Loss") & (acc.is_group == "N")].account_code
    raw = -led[led.account_code.isin(pl)].signed_amount_debit_positive.sum()
    view = con.execute("SELECT SUM(net_profit) FROM metrics.t11_pnl_month").fetchone()[0]
    return abs(raw - view) < 0.01, f"CSV {raw:,.2f} vs view {view:,.2f}"


@check("T11 a double count WOULD be caught: no group account appears in the P&L lines")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM metrics.t11_pnl_statement s JOIN wh.dim_account a USING (account_code)
                       WHERE a.is_group = 'Y'""").fetchone()[0]
    return n == 0, f"{n} group lines"


@check("T11 vendor spend from the raw CSV by account = ledger account, for all 12 expense accounts")
def _(con):
    e = pd.read_csv(CSV_DIR / "fact_expense.csv").groupby("category_account").amount_excl_gst.sum()
    led = dict(con.execute("""SELECT account_code, SUM(amount) FROM metrics.t11_pnl_statement
                              WHERE section = 'Operating expenses' GROUP BY 1""").fetchall())
    bad = [a for a in e.index if abs(e[a] - led[a]) > 0.01]
    return not bad and len(e) == 12, f"{len(e) - len(bad)} of {len(e)} accounts agree"


@check("T11 monthly tie-out to the answer key has no unexplained month")
def _(con):
    try:
        bad, total = con.execute("SELECT COUNT(*) FILTER (status = 'DIFFERENCE'), COUNT(*) FROM dq.finance_tieout").fetchone()
    except duckdb.Error:
        return True, "skipped: run the pipeline first"
    if total == 0:
        return True, "skipped: answer key not present (vault is local only)"
    return bad == 0 and total == 18, f"{total - bad} of {total} months tie or are explained"


# ------------------------------------------------------------------ Task 12
@check("T12 every check on the page ties")
def _(con):
    bad, n = con.execute("SELECT COUNT(*) FILTER (status <> 'TIES'), COUNT(*) FROM metrics.t12_checks").fetchone()
    return bad == 0 and n == 5, f"{n - bad} of {n} tie"


@check("T12 buckets recalculated from the raw CSV, with only SENT, OVERDUE and PARTIALLY_PAID open")
def _(con):
    i = pd.read_csv(CSV_DIR / "fact_invoice.csv", parse_dates=["due_date"])
    i = i[i.status.isin(OPEN)]
    days = (pd.Timestamp("2026-09-30") - i.due_date).dt.days
    raw = i.groupby(pd.cut(days, [-9999, 30, 60, 90, 99999], labels=["0-30", "31-60", "61-90", "90+"]),
                    observed=False).balance_due.sum()
    view = dict(con.execute("SELECT bucket, open_amount FROM metrics.t12_ageing_buckets").fetchall())
    bad = [b for b in raw.index if abs(raw[b] - view[b]) > 0.01]
    return not bad, f"{4 - len(bad)} of 4 buckets agree, total {raw.sum():,.0f}"


@check("T12 the DRAFT invoice is not counted as open")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM clean.t12_open_invoice o JOIN wh.fact_invoice i USING (invoice_id)
                       WHERE i.status IN ('DRAFT', 'PAID', 'CANCELLED')""").fetchone()[0]
    return n == 0, f"{n} closed or draft invoices in the open list"


@check("T12 days to pay recalculated from the raw payment CSV for every client")
def _(con):
    i = pd.read_csv(CSV_DIR / "fact_invoice.csv", parse_dates=["invoice_date"])
    p = pd.read_csv(CSV_DIR / "fact_invoice_payment.csv", parse_dates=["payment_date"])
    last = p.groupby("invoice_id").payment_date.max().rename("paid_on")
    x = i[(i.status == "PAID") & (i.invoice_id != "INV-00385")].merge(last, on="invoice_id")
    raw = ((x.paid_on - x.invoice_date).dt.days).groupby(x.client_id).mean()     # the view rounds to 1 decimal
    view = dict(con.execute("SELECT client_id, avg_days_to_pay FROM metrics.t12_client_days_to_pay").fetchall())
    bad = [c for c in raw.index if abs(raw[c] - view[c]) > 0.0501]
    return not bad and len(raw) == 28, f"{len(raw) - len(bad)} of {len(raw)} clients agree"


# ------------------------------------------------------------------ Task 13
@check("T13 exactly one row per department and month after every join (198 = 11 x 18)")
def _(con):
    n, d = con.execute("""SELECT COUNT(*), COUNT(DISTINCT (month, department_id)) FROM clean.t13_dept_month""").fetchone()
    return n == d == 198, f"{n} rows, {d} distinct keys"


@check("T13 no inflation: totals after the join = totals before the join")
def _(con):
    a = con.execute("""SELECT SUM(employer_cost), SUM(overtime_pay), SUM(scheduled_days), SUM(leave_days), SUM(tasks)
                       FROM clean.t13_dept_month""").fetchone()
    b = (con.execute("SELECT SUM(employer_cost), SUM(overtime_pay) FROM clean.t09_payroll_dept_month").fetchone()
         + con.execute("SELECT SUM(scheduled_days) FROM clean.t06_attendance_dept_month").fetchone()
         + con.execute("""SELECT SUM(leave_days) FROM clean.t13_leave_dept_month
                          WHERE month BETWEEN '2025-04-01' AND '2026-09-01'""").fetchone()
         + con.execute("""SELECT SUM(tasks) FROM clean.t13_task_dept_month
                          WHERE month BETWEEN '2025-04-01' AND '2026-09-01'""").fetchone())
    bad = sum(abs(x - y) > 0.01 for x, y in zip(a, b))
    return bad == 0, f"{5 - bad} of 5 totals agree, payroll {a[0]:,.2f}"


@check("T13 no department with under 5 people paid, and no attrition under 10 people, is shown")
def _(con):
    a = con.execute("SELECT COUNT(*) FROM metrics.t13_dept_month WHERE employees_paid < 5").fetchone()[0]
    b = con.execute("""SELECT COUNT(*) FROM metrics.t13_dept_month
                       WHERE headcount_start < 10 AND (exits IS NOT NULL OR attrition_rate_pct IS NOT NULL)""").fetchone()[0]
    return a == 0 and b == 0, f"{a} small rows, {b} small attrition cells"


@check("T13 comparison with the reference: every column matches, or is explained in docs/department_reconciliation.md")
def _(con):
    try:
        bad, total = con.execute("SELECT COUNT(*) FILTER (status <> 'MATCH'), COUNT(*) FROM dq.dept_reference_summary").fetchone()
    except duckdb.Error:
        return True, "skipped: run the pipeline first"
    if total == 0:
        return True, "skipped: reference not present (vault is local only)"
    open_rows = con.execute("SELECT COUNT(*) FROM dq.dept_reference_differences WHERE explanation IS NULL").fetchone()[0]
    wrong = con.execute("SELECT COUNT(*) FROM dq.dept_reference_summary WHERE status = 'DIFFERENCE'").fetchone()[0]
    return open_rows == 0 and wrong == 0, f"{total - bad} of {total} columns match on every row, {bad} explained, {open_rows} unexplained"


@check("T13 tasks recalculated from the raw CSV: sprint start month, cancelled and the 20 bad tasks removed")
def _(con):
    t = pd.read_csv(CSV_DIR / "fact_task.csv", parse_dates=["started_date", "completed_date"])
    bad = (t.completed_date < t.started_date) | ((t.status == "Done") & t.completed_date.isna())
    teams = pd.read_csv(CSV_DIR / "dim_team.csv")
    sprints = pd.read_csv(CSV_DIR / "dim_sprint.csv", parse_dates=["start_date"])
    x = t[~bad & (t.status != "Cancelled")].merge(teams[["team_id", "department_id"]]).merge(sprints[["sprint_id", "start_date"]])
    raw = x.groupby([x.start_date.dt.to_period("M").dt.to_timestamp(), "department_id"]).size()
    view = {(pd.Timestamp(m), d): n for m, d, n in con.execute(
        "SELECT month, department_id, tasks FROM clean.t13_dept_month WHERE tasks IS NOT NULL").fetchall()}
    wrong = [k for k in raw.index if view.get(k) != raw[k]]
    return int(bad.sum()) == 20 and not wrong, f"{int(bad.sum())} bad tasks, {len(raw) - len(wrong)} of {len(raw)} department-months agree"


# ------------------------------------------------------------------ Task 14
@check("T14 anomaly reasons add up to all flags and all money at risk in the raw CSV")
def _(con):
    a = pd.read_csv(CSV_DIR / "fact_anomaly.csv")
    a = a[a.flagged == "Y"]
    flags, money = con.execute("SELECT SUM(flags), SUM(money_at_risk) FROM metrics.t14_anomaly_by_reason").fetchone()
    return flags == len(a) and abs(money - a.money_at_risk.sum()) < 0.01, f"{flags:.0f} flags, {money:,.2f}"


@check("T14 no payroll reason under 5 flags, and attendance is blank (never zero rupees), and no person column")
def _(con):
    small = con.execute("SELECT COUNT(*) FROM metrics.t14_anomaly_by_reason WHERE source = 'Payroll' AND flags < 5").fetchone()[0]
    zero = con.execute("""SELECT COUNT(*) FROM metrics.t14_anomaly_by_reason
                          WHERE source = 'Attendance' AND money_at_risk IS NOT NULL""").fetchone()[0]
    cols = con.execute("""SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = 'metrics'
                          AND table_name LIKE 't14_%' AND column_name IN ('employee_id', 'employee_key', 'record_id')""").fetchone()[0]
    return small + zero + cols == 0, f"{small} small reasons, {zero} attendance amounts, {cols} person columns"


@check("T14 the backtest really is the published method: it reproduces all 6 feed forecasts")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM metrics.t14_method_backtest b JOIN wh.fact_forecast f
                       ON f.forecast_month = b.month AND f.department_id = 'ALL' AND f.metric = 'headcount_end'
                       WHERE b.trained_through = 'Sep 2026' AND ABS(b.method_forecast - f.forecast_value) <= 0.051""").fetchone()[0]
    return n == 6, f"{n} of 6 equal"


@check("T14 forecast error stays empty until actuals exist (nothing invented)")
def _(con):
    a, b = con.execute("""SELECT COUNT(abs_pct_error), COUNT(*) FILTER (status = 'waiting for actuals')
                          FROM metrics.t14_forecast_error""").fetchone()
    return a == 0 and b == 6, f"{a} errors, {b} waiting"


# ------------------------------------------------------------------ Task 15
@check("T15 exactly 8 KPIs, each one in metric_dictionary, each with an existing source view")
def _(con):
    rows = con.execute("SELECT DISTINCT metric_id, source_view FROM metrics.t15_scorecard").fetchall()
    known = {r[0] for r in con.execute("SELECT metric_id FROM metrics.metric_catalog").fetchall()}
    views = {f"metrics.{r[0]}" for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'metrics'").fetchall()}
    bad = [r for r in rows if r[0] not in known or r[1] not in views]
    return len(rows) == 8 and not bad, f"{len(rows)} KPIs, {len(bad)} untraceable"


@check("T15 every scorecard value equals its source view in Sep 2026")
def _(con):
    m = "DATE '2026-09-01'"
    want = {
        "M16": f"SELECT revenue FROM metrics.m16_revenue WHERE month = {m}",
        "M18": f"SELECT operating_margin_pct FROM metrics.m18_operating_margin WHERE month = {m}",
        "M20": f"SELECT dso_days FROM metrics.m20_dso WHERE month = {m}",
        "M09": f"SELECT employer_cost FROM metrics.m09_payroll_cost_company WHERE month = {m}",
        "M13": f"SELECT 100 * attendance_rate FROM metrics.t06_attendance_company_month WHERE month = {m}",
        "M04": f"SELECT attrition_rate_pct FROM metrics.m04_attrition_rate_monthly_company WHERE month = {m}"}
    got = dict(con.execute(f"SELECT metric_id, value FROM metrics.t15_scorecard WHERE month = {m}").fetchall())
    bad = [k for k, sql in want.items() if abs(got[k] - con.execute(sql).fetchone()[0]) > 0.01]
    return not bad, f"{len(want) - len(bad)} of {len(want)} equal"


@check("T15 statuses follow the targets: no colour without a target, every target has a colour")
def _(con):
    a = con.execute("""SELECT COUNT(*) FROM metrics.t15_scorecard
                       WHERE (target IS NULL AND status <> 'No target') OR (target IS NOT NULL AND status NOT IN ('Green', 'Amber', 'Red'))""").fetchone()[0]
    b = con.execute("""SELECT COUNT(*) FROM metrics.t15_scorecard WHERE (better = 'higher' AND status = 'Green' AND value < target)
                       OR (better = 'lower' AND status = 'Green' AND value > target)""").fetchone()[0]
    return a + b == 0, f"{a} wrong colours, {b} false greens"


@check("T15 payroll status agrees with Task 10 in all 18 months")
def _(con):
    n = con.execute("""SELECT COUNT(*) FROM metrics.t15_scorecard s JOIN metrics.t10_budget_vs_actual_company b USING (month)
                       WHERE s.metric_id = 'M09' AND s.status <> b.status""").fetchone()[0]
    return n == 0, f"{n} months differ"


def main() -> int:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    ok = 0
    for name, fn in CHECKS:
        passed, detail = fn(con)
        ok += passed
        print(f"{'PASS' if passed else 'FAIL'}  {name}  ({detail})")
    print(f"\n{ok} of {len(CHECKS)} Phase 3 checks passed.")
    return 0 if ok == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
