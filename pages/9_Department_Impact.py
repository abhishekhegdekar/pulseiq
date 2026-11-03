"""Task 13 (PQ-13) - Cross-department impact view.

Headcount, payroll, attendance, leave and tasks joined at one grain (department x month), compared with the
reference summary, and shown together on one chart. Reads ONLY metric views and dq tables.
"""
import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import BLUE, GREY, LAYOUT, ORANGE, PLOTLY_CONFIG, fmt_inr, fmt_month

st.title("Department impact")

st.info("""**Grain: one row per department and month.** Each source is summed to that grain first, then joined onto the headcount
table, which already has exactly one row per department and month, so nothing can be counted twice.
Executive Office (1 person) is hidden because its row would show one person's pay; it is in every company total.""")

PERIODS = {"Last 12 months (Oct 2025 – Sep 2026)": ("2025-10-01", "2026-09-01"),
           "FY 2026-27 to date (Apr – Sep 2026)": ("2026-04-01", "2026-09-01"),
           "All 18 months": ("2025-04-01", "2026-09-01")}
period = st.radio("Period", list(PERIODS), horizontal=True)
start, end = (pd.Timestamp(x) for x in PERIODS[period])
df = query("SELECT * FROM metrics.t13_dept_month WHERE month BETWEEN ? AND ?", (start, end))
n = df.month.nunique()

g = df.groupby("department_name").agg(
    cost=("employer_cost", "sum"), overtime=("overtime_cost", "sum"), paid=("employees_paid", "sum"),
    start_heads=("headcount_start", "sum"), exits=("exits", "sum"), hidden=("exits", lambda s: int(s.isna().sum())),
    leave=("leave_days", "sum"), heads=("headcount_end", "sum")).reset_index()
g["overtime_share"] = 100 * g.overtime / g.cost
g["cost_per_head"] = g.cost / g.paid
g["leave_per_head"] = g.leave / g.heads
g["attrition"] = 100 * g.exits / g.start_heads * 12          # annualised, so periods can be compared
chart = g[g.hidden == 0].copy()
small = g[g.hidden > 0].department_name.tolist()
hot = chart.sort_values("attrition", ascending=False).iloc[0]

# ------------------------------------------------------------------ the one chart
st.subheader(f"{hot.department_name} has the highest attrition ({hot.attrition:.1f}% a year) and pays "
             f"{hot.overtime_share:.1f}% of its cost as overtime")
sizes = 18 + 42 * (chart.cost / chart.cost.max()) ** 0.5
flat = chart.overtime_share < 0.05            # departments stacked at zero overtime get their labels listed beside them
fig = go.Figure(go.Scatter(
    x=chart.overtime_share, y=chart.attrition, mode="markers+text", text=[None if z else n for z, n in zip(flat, chart.department_name)],
    textposition="top center", marker=dict(size=sizes, color=[ORANGE if x == hot.department_name else BLUE for x in chart.department_name],
                                           opacity=0.75, line=dict(color="#fcfcfb", width=1)),
    customdata=chart[["cost", "cost_per_head", "leave_per_head"]],
    hovertext=chart.department_name,
    hovertemplate="<b>%{hovertext}</b><br>Overtime share %{x:.2f}%<br>Attrition %{y:.1f}% a year<br>"
                  "Payroll cost ₹%{customdata[0]:,.0f}<br>Cost per head ₹%{customdata[1]:,.0f} a month<br>"
                  "Leave %{customdata[2]:.2f} days per head a month<extra></extra>"))
fig.update_layout(**{**LAYOUT, "height": 460}, xaxis_title="Overtime share of payroll cost (%)", yaxis_title="Attrition (% a year, annualised)")
top_y = chart.attrition.max() * 1.15
fig.update_xaxes(range=[-0.25, chart.overtime_share.max() * 1.12], showgrid=True, gridcolor="rgba(128,128,128,0.12)")
fig.update_yaxes(range=[-3, top_y])
label_y = None
for _, d in chart[flat].sort_values("attrition", ascending=False).iterrows():
    label_y = d.attrition if label_y is None else min(d.attrition, label_y - top_y * 0.065)
    fig.add_annotation(x=0.22, y=label_y, text=f"{d.department_name} ({d.attrition:.1f}%)", showarrow=False, xanchor="left",
                       font=dict(size=12))
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
hidden_txt = f" {', '.join(small)} is left out because its attrition falls under the 10-person minimum in part of this period." if small else ""
st.caption("Bubble size = payroll cost. Six departments sit at or near zero overtime because their roles are not overtime-eligible, "
           f"so compare overtime only among the eligible ones.{hidden_txt}")

t = g.sort_values("cost", ascending=False)
show = t.assign(att=["hidden" if h else f"{a:.1f}%" for h, a in zip(t.hidden, t.attrition)]).rename(columns={
    "department_name": "Department", "cost": "Payroll cost", "cost_per_head": "Cost per head (month)", "overtime": "Overtime cost",
    "overtime_share": "Overtime share", "att": "Attrition (annualised)", "leave_per_head": "Leave days per head (month)"})[
    ["Department", "Payroll cost", "Cost per head (month)", "Overtime cost", "Overtime share", "Attrition (annualised)",
     "Leave days per head (month)"]]
st.dataframe(show.style.format({"Payroll cost": "₹{:,.0f}", "Cost per head (month)": "₹{:,.0f}", "Overtime cost": "₹{:,.0f}",
                                "Overtime share": "{:.2f}%", "Leave days per head (month)": "{:.2f}"}),
             hide_index=True, use_container_width=True, height=36 * (len(show) + 1) + 3)

with st.expander("One row per department and month"):
    months = sorted(df.month.dt.date.unique())
    choice = st.select_slider("Month", options=months, value=months[-1], format_func=fmt_month)
    m = df[df.month.dt.date == choice].sort_values("employer_cost", ascending=False)
    st.dataframe(m[["department_name", "headcount_end", "employees_paid", "employer_cost", "overtime_cost", "overtime_hours",
                    "leave_days_per_head", "attendance_rate", "attrition_rate_pct", "tasks", "tasks_done"]],
                 hide_index=True, use_container_width=True)

# ------------------------------------------------------------------ reference comparison
st.header("Comparison with the reference summary")
try:
    ref = query("SELECT * FROM dq.dept_reference_summary ORDER BY sort_order")
    notes = query("SELECT * FROM dq.dept_reference_differences ORDER BY field, month")
except duckdb.Error:
    ref, notes = pd.DataFrame(), pd.DataFrame()
if ref.empty:
    st.warning("Reference file not present on this machine. Copy 04_Validation_Vault into the repository folder and run: "
               "python -m pipeline.reconcile_dept")
else:
    same = int((ref.rows_different == 0).sum())
    st.subheader(f"{same} of {len(ref)} columns match the reference on every department-month")
    st.dataframe(ref.rename(columns={"field": "Column", "rows_compared": "Rows compared", "rows_matching": "Rows matching",
                                     "rows_different": "Rows different", "our_total": "Our total", "reference_total": "Reference total",
                                     "status": "Status"})[["Column", "Rows compared", "Rows matching", "Rows different", "Our total",
                                                           "Reference total", "Status"]].style.format(
        {"Our total": "{:,.2f}", "Reference total": "{:,.2f}"}), hide_index=True, use_container_width=True, height=36 * (len(ref) + 1) + 3)
    if not notes.empty:
        st.markdown("**Differences that remain**")
        st.dataframe(notes.assign(month=notes.month.dt.strftime("%b %Y"), explanation=notes.explanation.fillna("Not explained yet: investigate")),
                     hide_index=True, use_container_width=True)
        st.markdown("**Why:** our contract quarantined 20 tasks with impossible dates (finished before they started, or Done with no date). "
                    "The reference still counts them. Each gap equals those tasks exactly, so we keep them out and explain the gap. "
                    "Tasks are placed in the month their sprint starts, as the reference does.")
        st.caption("Rows for groups under 5 people are not listed, but they are counted in the summary above.")

with st.expander("Think for yourself: overtime is high where attrition is high. Does overtime cause attrition?"):
    st.markdown("""
**The chart cannot prove that.** It shows two things moving together across about nine departments, at one point in time.

* **Reverse cause:** people leave, so the ones who stay work overtime to cover. Attrition would then cause overtime.
* **A third cause:** a hard team, a difficult manager, or a shift-based job can push both up.
* **Eligibility:** only some roles can earn overtime, so most departments sit at zero whatever their attrition. Engineering and
  Product & Design have high attrition with no overtime pay at all, so overtime is clearly not the only reason people leave.
* **It does not even hold everywhere:** over the last 12 months Customer Support has the highest overtime share and one of the lowest
  attrition rates.

To test it I would look at timing (does overtime rise *before* exits, or after?), compare leavers and stayers inside the same eligible
team, and read the exit reasons.
""")
