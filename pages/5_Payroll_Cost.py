"""Task 9 (PQ-09) - Payroll cost dashboard and reconciliation.

Gross pay, net pay and employer cost by department and month, cost per employee and its trend,
then the proof: our totals reconciled with the answer key, and the rows we excluded and why.

Privacy: only totals and averages. No individual salary is shown anywhere; groups under 5 people are hidden.
Reads ONLY metric views and the dq.* reconciliation tables (dashboard/db.py refuses anything else).
"""
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import BLUE, GREY, LAYOUT, ORANGE, PLOTLY_CONFIG, fmt_inr, fmt_month

st.title("Payroll cost")

# ------------------------------------------------------------------ filters
months = query("SELECT month FROM metrics.t09_payroll_company_month ORDER BY month").month.dt.date.tolist()
depts = query("SELECT DISTINCT department_id, department_name FROM metrics.t09_payroll_dept_month ORDER BY department_name")
f1, f2 = st.columns([2, 3])
picked = f1.multiselect("Department", depts.department_name.tolist(), placeholder="All departments")
start, end = f2.select_slider("Months", options=months, value=(months[0], months[-1]), format_func=fmt_month)
if start == end:
    st.warning("Pick a range of at least two months.")
    st.stop()
all_depts = len(picked) == 0
ids = tuple(depts[depts.department_name.isin(picked)].department_id) if picked else tuple(depts.department_id)
in_list = ", ".join("?" for _ in ids)
scope = "the whole company" if all_depts else ", ".join(picked)

COLS = """SUM(employees_paid) AS employees_paid, SUM(gross_pay) AS gross_pay, SUM(net_pay) AS net_pay,
          SUM(employer_cost) AS employer_cost, SUM(fixed_pay) AS fixed_pay, SUM(variable_pay) AS variable_pay,
          SUM(overtime_pay) AS overtime_pay, SUM(employee_deductions) AS employee_deductions,
          SUM(employer_contributions) AS employer_contributions"""
if all_depts:
    m = query(f"SELECT month, {COLS} FROM metrics.t09_payroll_company_month WHERE month BETWEEN ? AND ? "
              "GROUP BY 1 ORDER BY 1", (start, end))
else:
    m = query(f"SELECT month, {COLS} FROM metrics.t09_payroll_dept_month WHERE month BETWEEN ? AND ? "
              f"AND department_id IN ({in_list}) GROUP BY 1 ORDER BY 1", (start, end, *ids))
m["cpe"] = m.employer_cost / m.employees_paid
m["fixed_cpe"] = (m.employer_cost - m.variable_pay) / m.employees_paid
t = m.sum(numeric_only=True)
person_months = t.employees_paid

# ------------------------------------------------------------------ KPI cards
k = st.columns(5)
k[0].metric("Employer cost", fmt_inr(t.employer_cost), help="M09: gross pay + employer PF and ESI")
k[1].metric("Gross pay", fmt_inr(t.gross_pay), help="M07: earnings before deductions, incl. overtime and variable pay")
k[2].metric("Net pay", fmt_inr(t.net_pay), help="M08: take-home pay after employee deductions")
k[3].metric("Cost per employee / month", fmt_inr(t.employer_cost / person_months),
            help="M10: employer cost / employees paid, averaged over the months shown")
k[4].metric("People paid (latest month)", f"{int(m.employees_paid.iloc[-1])}")
st.caption(f"Showing {scope}, {fmt_month(start)} to {fmt_month(end)}. Totals and averages only; departments under "
           "5 people are hidden (Executive Office is only inside company totals). 4 bad payroll rows are excluded "
           "(see reconciliation below).")

# ------------------------------------------------------------------ 1. monthly cost trend
pk = m.loc[m.employer_cost.idxmax()]
st.subheader(f"Employer cost peaked in {fmt_month(pk.month)} at {fmt_inr(pk.employer_cost)}, "
             f"{pk.employer_cost / m.employer_cost.median():.2f}x a typical month")
fig = go.Figure([
    go.Bar(x=m.month, y=m.employer_cost - m.variable_pay, name="Fixed pay, overtime and employer PF/ESI", marker_color=BLUE,
           hovertemplate="%{x|%b %Y}: ₹%{y:,.0f}<extra></extra>"),
    go.Bar(x=m.month, y=m.variable_pay, name="Variable pay (bonus, incentives)", marker_color=ORANGE,
           hovertemplate="%{x|%b %Y}: ₹%{y:,.0f} variable<extra></extra>"),
])
fig.update_layout(**{**LAYOUT, "barmode": "stack", "bargap": 0.3, "showlegend": True,
                     "legend": dict(orientation="h", y=1.1, x=0, traceorder="normal")})
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
var_share = 100 * t.variable_pay / t.gross_pay
st.markdown(f"**Insight:** variable pay is {var_share:.1f}% of gross pay but arrives in bursts (April annual bonus, "
            "quarter-end incentives), which is why cost jumps in April and at every quarter end. The fixed part "
            f"grew from {fmt_inr(m.employer_cost.iloc[0] - m.variable_pay.iloc[0])} to "
            f"{fmt_inr(m.employer_cost.iloc[-1] - m.variable_pay.iloc[-1])} a month.")

left, right = st.columns(2)

# ------------------------------------------------------------------ 2. cost per employee trend
with left:
    first, last = m.fixed_cpe.iloc[0], m.fixed_cpe.iloc[-1]
    st.subheader(f"Cost per employee without bonuses moved {100 * (last / first - 1):+.1f}% "
                 f"({fmt_inr(first)} → {fmt_inr(last)})")
    fig = go.Figure([
        go.Scatter(x=m.month, y=m.cpe, name="All pay", mode="lines", line=dict(color=GREY, width=2),
                   hovertemplate="%{x|%b %Y}: ₹%{y:,.0f} per employee<extra></extra>"),
        go.Scatter(x=m.month, y=m.fixed_cpe, name="Excluding variable pay", mode="lines+markers",
                   line=dict(color=BLUE, width=2), marker=dict(size=7),
                   hovertemplate="%{x|%b %Y}: ₹%{y:,.0f} excl. variable<extra></extra>"),
    ])
    fig.update_layout(**{**LAYOUT, "showlegend": True, "legend": dict(orientation="h", y=1.12, x=0)})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown("**Insight:** the grey line jumps with every bonus month; the blue line (bonus taken out) shows the "
                "underlying trend. Part-month joiners pull the average down (M10 caveat).")

# ------------------------------------------------------------------ 3. by department
with right:
    d = query(f"""SELECT department_name, SUM(employer_cost) AS cost, SUM(employees_paid) AS pm
                  FROM metrics.t09_payroll_dept_month WHERE month BETWEEN ? AND ? AND department_id IN ({in_list})
                  GROUP BY 1 ORDER BY cost""", (start, end, *ids))
    d["cpe"] = d.cost / d.pm
    top = d.iloc[-1]
    st.subheader(f"{top.department_name} carries {100 * top.cost / d.cost.sum():.0f}% of the cost shown")
    hl = set(picked) if picked else {top.department_name}
    fig = go.Figure(go.Bar(x=d.cost, y=d.department_name, orientation="h",
                           marker_color=[BLUE if n in hl else GREY for n in d.department_name],
                           text=[fmt_inr(v) for v in d.cost], textposition="outside", cliponaxis=False,
                           customdata=d.cpe, hovertemplate="%{y}: ₹%{x:,.0f}<br>₹%{customdata:,.0f} per employee per month"
                                                           "<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "height": max(260, 32 * len(d)), "margin": dict(l=8, r=70, t=8, b=8)})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    hi = d.loc[d.cpe.idxmax()]
    st.markdown(f"**Insight:** most expensive per head: **{hi.department_name}** at {fmt_inr(hi.cpe)} per employee "
                "per month (hover for every department).")

# ------------------------------------------------------------------ 4. gross to employer cost bridge
st.subheader("From gross pay to what people take home and what the company pays")
c1, c2 = st.columns([3, 2])
with c1:
    fig = go.Figure(go.Waterfall(
        orientation="v", measure=["absolute", "relative", "total", "relative", "total"],
        x=["Gross pay", "Employee deductions (PF, tax, PT)", "Net pay", "Employer PF + ESI", "Employer cost"],
        y=[t.gross_pay, -t.employee_deductions, 0, t.employer_contributions, 0],
        text=[fmt_inr(v) for v in [t.gross_pay, -t.employee_deductions, t.net_pay, t.employer_contributions,
                                   t.employer_cost]],
        textposition="outside", cliponaxis=False,
        increasing=dict(marker=dict(color=ORANGE)), decreasing=dict(marker=dict(color=GREY)),
        totals=dict(marker=dict(color=BLUE)), connector=dict(line=dict(color="#c3c2b7", width=1))))
    fig.update_layout(**{**LAYOUT, "height": 340})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
with c2:
    st.markdown(f"""
* **Gross pay** {fmt_inr(t.gross_pay)}: what people earn (fixed, overtime, variable).
* minus **employee deductions** {fmt_inr(t.employee_deductions)} ({100 * t.employee_deductions / t.gross_pay:.1f}%)
  = **net pay** {fmt_inr(t.net_pay)}, the take-home.
* **Employer cost** = gross + employer PF/ESI {fmt_inr(t.employer_contributions)} = **{fmt_inr(t.employer_cost)}**,
  the number Finance budgets (M09).
""")

lv = query("""SELECT job_level, SUM(employer_cost) / SUM(employees_paid) AS cpe, MAX(employees_paid) AS people
              FROM metrics.t09_payroll_level_month WHERE month BETWEEN ? AND ? GROUP BY 1 ORDER BY 1""", (start, end))
with st.expander("Cost per employee by job level (whole company, levels with 5+ people)"):
    st.dataframe(lv.rename(columns={"job_level": "Level", "cpe": "Cost per employee / month", "people": "People (max month)"})
                 .style.format({"Cost per employee / month": "₹{:,.0f}"}), hide_index=True, use_container_width=True)

# ================================================================== RECONCILIATION
st.divider()
st.header("Reconciliation with the answer key")
try:
    rec = query("SELECT * FROM dq.payroll_reconciliation ORDER BY month")
    eff = query("SELECT * FROM dq.payroll_exclusion_effect ORDER BY check_id")
    exc = query("SELECT payroll_item_id, check_id, month, department_name, run_id FROM dq.payroll_excluded_rows")
except Exception:
    st.warning("Reconciliation not run yet: copy 04_Validation_Vault from the kit, then run `python run_pipeline.py`.")
    st.stop()
okm = int((rec.payroll_status == "RECONCILED").sum())
before = int((rec.diff_gross_before.abs() > 0.01).sum())
r1, r2, r3 = st.columns(3)
r1.metric("Months reconciled (payroll)", f"{okm} of {len(rec)}", help="employees paid, gross, net and employer cost "
          "all equal the key within ₹0.01")
r2.metric("Months that differed before exclusions", f"{before}")
r3.metric("Rows excluded", f"{int(eff.rows_excluded.sum())}")

show = rec.assign(**{
    "Month": rec.month.dt.strftime("%b %Y"),
    "Employees (key / ours)": rec.key_employees.astype(int).astype(str) + " / " + rec.our_employees.astype(int).astype(str),
    "Gross, key": rec.key_gross, "Gross, ours": rec.our_gross, "Gross diff": rec.diff_gross,
    "Net diff": rec.diff_net, "Employer cost, key": rec.key_employer_cost, "Employer cost diff": rec.diff_employer_cost,
    "Payroll": rec.payroll_status.map({"RECONCILED": "✅ reconciled", "DIFFERENCE": "❌ difference"}),
    "Ledger salary diff": rec.diff_ledger,
    "Ledger": rec.ledger_status.map({"RECONCILED": "✅ reconciled", "DIFFERENCE": "⚠️ explained"}),
})[["Month", "Employees (key / ours)", "Gross, key", "Gross diff", "Net diff",
    "Employer cost diff", "Payroll", "Ledger salary diff", "Ledger"]]
st.dataframe(show.style.format({c: "₹{:,.2f}" for c in show.columns if c not in ("Month", "Employees (key / ours)",
                                                                                  "Payroll", "Ledger")}),
             hide_index=True, use_container_width=True, height=36 * (len(show) + 1) + 3)
st.markdown(f"""
**Result:** after excluding 4 rows, all {len(rec)} months reconcile with the answer key to the paisa on employees paid,
gross pay, net pay and employer cost. Before the exclusions {before} months were overstated.

**One remaining difference, explained (not a payroll error):** in June 2026 the *ledger* shows
₹{rec.diff_ledger.max():,.2f} more salary expense than the payroll run. The payroll side matches the key; the journal
entry posted to the ledger is wrong (quality check DQ-C01 raised an alert). Finance must correct the journal; we do not
change payroll to match a wrong ledger.
""")

st.subheader("Excluded rows and why")
st.dataframe(eff.rename(columns={"check_id": "Check", "reason": "Reason", "rows_excluded": "Rows",
                                 "gross_removed": "Gross removed", "net_removed": "Net removed",
                                 "employer_cost_removed": "Employer cost removed"})
             .style.format({"Gross removed": "₹{:,.2f}", "Net removed": "₹{:,.2f}", "Employer cost removed": "₹{:,.2f}"}),
             hide_index=True, use_container_width=True)
st.dataframe(exc.rename(columns={"payroll_item_id": "Row id", "check_id": "Check", "month": "Month",
                                 "department_name": "Department", "run_id": "Payroll run"}),
             hide_index=True, use_container_width=True)
st.markdown("""
* **Duplicates (DQ-C03):** the same employee appears twice in one payroll run with a new row id. We keep the first
  row (lowest id) and exclude the copy: a person is paid once per run.
* **Orphans (DQ-C04):** the employee id does not exist in the employee master. We cannot tell whose cost it is or
  which department it belongs to, so it is excluded until HR confirms the person.
* The rows stay in the warehouse (nothing is deleted); every metric leaves them out. Amounts are shown per check,
  not per row, so no one's pay can be read off this page.
""")

with st.expander("How I would tell the finance head"):
    st.markdown("""
> "Payroll for all 18 months now matches the reference totals exactly. To get there we set aside four payroll lines:
> two were duplicate copies of a payslip and two belonged to employee ids that are not in the HR master. I have listed
> them with their payroll runs so your team can confirm with HR and correct the source, and there is one separate
> ₹18,450 posting in June's ledger that should be reviewed."
""")

with st.expander("Where these numbers come from"):
    st.markdown("""
| Item | Source |
|---|---|
| Cards, trend, departments, bridge | `metrics.t09_payroll_company_month` / `metrics.t09_payroll_dept_month` (= M07, M08, M09, M10) |
| Job levels | `metrics.t09_payroll_level_month` |
| Reconciliation | `dq.payroll_reconciliation` (built by `python -m pipeline.reconcile_payroll` from the PQ-09 answer key) |
| Excluded rows | `dq.payroll_excluded_rows`, `dq.payroll_exclusion_effect` (from quality checks DQ-C03, DQ-C04) |
""")
