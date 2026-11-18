"""Task 10 (PQ-10) - Budget versus actual, and KPI targets.

Payroll employer cost against the department budget (variance, variance %, traffic light, ranking), and four
people/team KPIs against kpi_targets. The sign rule and the traffic-light rules are printed on the page.
Reads ONLY metric views (dashboard/db.py refuses anything else).
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import BLUE, GREY, LAYOUT, PLOTLY_CONFIG, STATUS, fmt_inr, fmt_month

st.title("Budget vs actual and KPI targets")

st.info("""**Sign rule: variance = actual − budget.** A **positive** variance is an **overspend** (bad); a negative variance
is an underspend. Variance % = variance ÷ budget × 100. Actual = payroll employer cost (M09), after the 4 excluded rows.
Status: 🟢 at or under budget · 🟠 over by up to 2% · 🔴 over by more than 2%.""")

PERIODS = {"FY 2026-27 to date (Apr – Sep 2026)": ("2026-04-01", "2026-09-01"),
           "FY 2025-26 (Apr 2025 – Mar 2026)": ("2025-04-01", "2026-03-01"),
           "All 18 months": ("2025-04-01", "2026-09-01")}
period = st.radio("Period", list(PERIODS), horizontal=True)
start, end = (pd.Timestamp(x) for x in PERIODS[period])


def icon(s):
    return STATUS.get(s, STATUS["No target"])[1] + " " + s


# ------------------------------------------------------------------ company budget vs actual
co = query("SELECT * FROM metrics.t10_budget_vs_actual_company WHERE month BETWEEN ? AND ? ORDER BY month",
           (start, end))
bud, act = co.budget.sum(), co.actual.sum()
var = act - bud
pct = 100 * var / bud
status = "Green" if act <= bud else ("Amber" if act <= bud * 1.02 else "Red")
k = st.columns(5)
k[0].metric("Budget", fmt_inr(bud))
k[1].metric("Actual", fmt_inr(act))
k[2].metric("Variance (+ = overspend)", ("+" if var > 0 else "−") + fmt_inr(abs(var)), f"{pct:+.2f}%",
            delta_color="inverse")
k[3].metric("Status", icon(status))
k[4].metric("Months over budget", f"{int((co.variance > 0).sum())} of {len(co)}")

left, right = st.columns(2)
with left:
    st.subheader(f"Company payroll is {abs(pct):.2f}% {'over' if var > 0 else 'under'} budget in {period.split(' (')[0]}")
    fig = go.Figure([
        go.Scatter(x=co.month, y=co.budget, name="Budget", mode="lines", line=dict(color=GREY, width=2, dash="dot"),
                   hovertemplate="%{x|%b %Y} budget: ₹%{y:,.0f}<extra></extra>"),
        go.Scatter(x=co.month, y=co.actual, name="Actual", mode="lines+markers", line=dict(color=BLUE, width=2),
                   marker=dict(size=7), hovertemplate="%{x|%b %Y} actual: ₹%{y:,.0f}<extra></extra>"),
    ])
    fig.update_layout(**{**LAYOUT, "showlegend": True, "legend": dict(orientation="h", y=1.1, x=0)})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown("**Insight:** the budget already expects the April bonus and quarter-end incentive months, so the "
                "two lines move together; the gap between them is the variance on the right.")
with right:
    worst = co.loc[co.variance_pct.idxmax()]
    st.subheader(f"Largest monthly overspend: {fmt_month(worst.month)} ({worst.variance_pct:+.2f}%)")
    fig = go.Figure(go.Bar(
        x=co.month, y=co.variance_pct, marker_color=[STATUS[s][0] for s in co.status],
        text=[STATUS[s][1] for s in co.status], textposition="outside", cliponaxis=False,
        customdata=co[["variance", "status"]],
        hovertemplate="%{x|%b %Y}: %{y:+.2f}% (₹%{customdata[0]:+,.0f}) %{customdata[1]}<extra></extra>"))
    fig.add_hline(y=0, line=dict(color="#c3c2b7", width=1))
    fig.update_layout(**{**LAYOUT, "bargap": 0.3, "margin": dict(l=8, r=8, t=24, b=8)}, yaxis_ticksuffix="%")
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown("**Insight:** bars above zero are overspend. Colour and icon follow the status rule above.")

# ------------------------------------------------------------------ department ranking
dv = query("""SELECT department_name, SUM(budget) AS budget, SUM(actual) AS actual, SUM(variance) AS variance,
                     COUNT(*) FILTER (variance > 0) AS months_over, COUNT(*) AS months,
                     MAX(variance_pct) AS worst_month_pct
              FROM metrics.t10_budget_vs_actual WHERE month BETWEEN ? AND ? GROUP BY 1""", (start, end))
dv["variance_pct"] = 100 * dv.variance / dv.budget
dv["status"] = [("No budget" if pd.isna(b) else "Green" if a <= b else "Amber" if a <= b * 1.02 else "Red")
                for a, b in zip(dv.actual, dv.budget)]
dv = dv.sort_values("variance", ascending=False).reset_index(drop=True)
dv.index = dv.index + 1
top2 = dv.head(2)
st.subheader(f"Ranked by overspend: {top2.iloc[0].department_name} and {top2.iloc[1].department_name} are furthest over budget")
show = dv.assign(Status=dv.status.map(icon), **{"Months over": dv.months_over.astype(str) + " of " + dv.months.astype(str)})
show = show.rename(columns={"department_name": "Department", "budget": "Budget", "actual": "Actual",
                            "variance": "Variance (+ = over)", "variance_pct": "Variance %",
                            "worst_month_pct": "Worst month %"})[
    ["Department", "Budget", "Actual", "Variance (+ = over)", "Variance %", "Status", "Months over", "Worst month %"]]
st.dataframe(show.style.format({"Budget": "₹{:,.0f}", "Actual": "₹{:,.0f}",
                                "Variance (+ = over)": lambda v: "–" if pd.isna(v) else f"{'+' if v > 0 else '−'}₹{abs(v):,.0f}",
                                "Variance %": "{:+.2f}%", "Worst month %": "{:+.1f}%"}, na_rep="–"),
             use_container_width=True, height=36 * (len(show) + 1) + 3)
st.caption("Ranked by variance in rupees (the money at stake); variance % is beside it so a small department's swing "
           "is visible too. Executive Office (1 person) is hidden: its budget line would show one person's pay; it is "
           "inside the company total.")

grid = query("""SELECT month, department_name, status, variance_pct FROM metrics.t10_budget_vs_actual
                WHERE month BETWEEN ? AND ?""", (start, end))
grid["cell"] = grid.status.map(lambda s: STATUS.get(s, STATUS["No target"])[1]) + " " + \
    grid.variance_pct.map(lambda v: "no budget" if pd.isna(v) else f"{v:+.1f}%")
gp = grid.pivot(index="department_name", columns="month", values="cell")
gp.columns = [c.strftime("%b %y") for c in gp.columns]
with st.expander("Status by department and month"):
    st.dataframe(gp, use_container_width=True)

# ------------------------------------------------------------------ recommendations for the top 2
st.subheader("Recommendations for the two biggest overspenders")
detail = query("""SELECT * FROM metrics.t10_budget_vs_actual WHERE month BETWEEN ? AND ?""", (start, end))
recs = []
for _, d in top2.iterrows():
    x = detail[detail.department_name == d.department_name].sort_values("month")
    w = x.loc[x.variance.idxmax()]
    fixed = (x.actual - x.variable_pay) / x.employees_paid
    heads = f"{int(x.employees_paid.iloc[0])} → {int(x.employees_paid.iloc[-1])} people paid"
    rest = d.variance - w.variance            # the other months of the period together
    bonus_month = w.variable_pay > 0.1 * w.actual
    worst_txt = (f"{fmt_month(w.month)} alone was {fmt_inr(w.variance)} over"
                 + (f" (a bonus month, {fmt_inr(w.variable_pay)} of variable pay)" if bonus_month else ""))
    rest_txt = (f"the other {len(x) - 1} months together were {fmt_inr(abs(rest))} "
                + ("under budget" if rest <= 0 else "over budget"))
    if rest <= 0:
        action = (f"The overspend is the {fmt_month(w.month)} payout, not running cost. Agree the bonus/incentive pool "
                  "with Finance before it is paid and budget that month at the approved amount; keep the monthly "
                  "budget as it is.")
    else:
        action = (f"Beyond {fmt_month(w.month)}, running cost is creeping up (fixed cost per person "
                  f"{fmt_inr(fixed.iloc[0])} → {fmt_inr(fixed.iloc[-1])}). Re-base the monthly budget on current pay "
                  "levels after the pay revision, and put further hires or pay changes through a budget check first.")
    recs.append(f"""**{d.department_name}: {fmt_inr(d.variance)} over ({d.variance_pct:+.2f}%), over budget in {int(d.months_over)} of
{int(d.months)} months.** {worst_txt}; {rest_txt}. {heads[0].upper() + heads[1:]}. *Recommendation:* {action}
Goal: within 2% of budget (🟠 or better) every month next quarter, reviewed monthly by the department head and Finance.""")
st.markdown("\n\n".join(f"{i}. {r}" for i, r in enumerate(recs, 1)))

# ================================================================== KPI targets
st.divider()
st.header("KPIs against targets")
rules = query("SELECT kpi AS KPI, direction AS Direction, green AS \"🟢 Green\", amber AS \"🟠 Amber\", red AS \"🔴 Red\", "
              "target_source AS \"Target from\" FROM metrics.t10_status_rules ORDER BY sort_order")
st.dataframe(rules, hide_index=True, use_container_width=True)
st.caption("Targets come from `kpi_targets` for each department and month. kpi_targets gives the target only, so the "
           "amber tolerance is our written rule. ⚪ = no target set (Legal & Compliance has no task board); "
           "hidden = the metric is suppressed for a small group.")

kmonths = query("SELECT DISTINCT month FROM metrics.t10_kpi_status WHERE month BETWEEN ? AND ? ORDER BY month",
                (start, end)).month.dt.date.tolist()
kmonth = st.select_slider("KPI month", options=kmonths, value=kmonths[-1], format_func=fmt_month)
ks = query("SELECT * FROM metrics.t10_kpi_status WHERE month = ? ORDER BY department_name, sort_order", (kmonth,))
UNIT = {"Attendance rate": "%", "Overtime share": "%", "Monthly attrition": "%", "Task completion": "%"}


def cell(r):
    if r.status in ("No target", "Hidden"):
        return f"⚪ {r.status.lower()}"
    return f"{STATUS[r.status][1]} {r.actual:.1f}{UNIT[r.kpi]} (target {r.target:g}{UNIT[r.kpi]})"


ks["cell"] = ks.apply(cell, axis=1)
kp = ks.rename(columns={"department_name": "Department"}).pivot(index="Department", columns="kpi", values="cell")[
    ["Attendance rate", "Overtime share", "Monthly attrition", "Task completion"]]
reds = int((ks.status == "Red").sum())
st.subheader(f"{fmt_month(kmonth)}: {int((ks.status == 'Green').sum())} green, {int((ks.status == 'Amber').sum())} amber, "
             f"{reds} red out of {int(ks.status.isin(['Green', 'Amber', 'Red']).sum())} KPI checks")
st.dataframe(kp, use_container_width=True, height=36 * (len(kp) + 1) + 3)

allk = query("""SELECT kpi, status, COUNT(*) AS n FROM metrics.t10_kpi_status WHERE month BETWEEN ? AND ?
                GROUP BY 1, 2""", (start, end))
cnt = allk.pivot(index="kpi", columns="status", values="n").fillna(0)
for c in ["Green", "Amber", "Red"]:
    if c not in cnt:
        cnt[c] = 0
cnt["checked"] = cnt[["Green", "Amber", "Red"]].sum(axis=1)
cnt = cnt.sort_values("Red")
fig = go.Figure([go.Bar(y=cnt.index, x=100 * cnt[c] / cnt.checked, name=c, orientation="h",
                        marker_color=STATUS[c][0], marker_line=dict(color="#fcfcfb", width=1),
                        customdata=cnt[c], hovertemplate="%{y}: %{customdata:.0f} " + c.lower() +
                        " department-months (%{x:.0f}%)<extra></extra>") for c in ["Green", "Amber", "Red"]])
fig.update_layout(**{**LAYOUT, "barmode": "stack", "height": 230, "showlegend": True,
                     "legend": dict(orientation="h", y=1.18, x=0, traceorder="normal")}, xaxis_ticksuffix="%")
worst_kpi = cnt.index[-1]
st.subheader(f"Over the period, {worst_kpi.lower()} misses its target most often "
             f"({100 * cnt.loc[worst_kpi, 'Red'] / cnt.loc[worst_kpi, 'checked']:.0f}% of department-months red)")
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
st.markdown("**Insight:** monthly attrition is red often because one exit in a team of 20 is already 5%, five times "
            "the 1% target. Treat a single red month as noise and look at the 12-month rate on the Attrition page; "
            "attendance reds cluster in the leave-heavy months shown on the Attendance page.")

with st.expander("Verification: 3 department-months checked by hand (python -m tests.hand_checks_budget)"):
    st.markdown("""
| Department-month | Budget | Actual (employer cost, from `fact_payroll.csv`) | Variance = actual − budget | Variance % | Status | View equal? |
|---|---|---|---|---|---|---|
| Sales, May 2025 | ₹41,43,000 | ₹45,64,346.52 (40 payslips) | **+₹4,21,346.52** (overspend) | 4,21,346.52 ÷ 41,43,000 = **+10.17%** | 🔴 Red | ✅ |
| Data & AI, Jun 2026 | ₹54,75,000 | ₹60,83,765.18 (49 payslips) | **+₹6,08,765.18** (overspend) | **+11.12%** | 🔴 Red | ✅ |
| Engineering, Feb 2026 | ₹1,97,85,000 | ₹1,82,57,769.48 (158 payslips) | **−₹15,27,230.52** (underspend) | **−7.72%** | 🟢 Green | ✅ |
""")

with st.expander("If the budget was never updated after a hiring freeze"):
    st.markdown("""
A stale budget makes every department look *under* budget and hides real problems. To show it fairly:
label the budget as *original plan (pre-freeze)*; add a re-forecast line (current headcount × current cost per person)
and report variance against both; split each variance into a **headcount effect** (fewer people than planned) and a
**rate effect** (cost per person above or below plan), so a department that is cheaper only because it could not hire
is not praised for "savings"; and do not let an underspend in one month hide an overspend in cost per person.
""")
