"""Task 15 (PQ-15) - Executive company-health scorecard: 8 KPIs on one A4 page.

Every number comes from metrics.t15_scorecard, which reads metric views only. Reads nothing else.
"""
import pandas as pd
import streamlit as st

from dashboard.db import query
from dashboard.style import STATUS, fmt_inr, fmt_month

PAGES = {"pnl": ("pages/7_Profit_and_Loss.py", "Profit and loss"),
         "cash": ("pages/8_Receivables_and_Cash.py", "Receivables and cash"),
         "budget": ("pages/6_Budget_and_KPIs.py", "Budget and KPIs"),
         "attendance": ("pages/2_Attendance_and_Leave.py", "Attendance and leave"),
         "payroll": ("pages/5_Payroll_Cost.py", "Payroll cost"),
         "attrition": ("pages/3_Attrition.py", "Attrition"),
         "teams": ("pages/4_Team_Productivity.py", "Team productivity")}
ARROW = {"Better": "▲ better", "Worse": "▼ worse", "Flat": "● flat", "No earlier month": "–"}

# One A4 sheet: browser menus, the sidebar and the selector are left out of print
st.markdown("""<style>
@media print {
  @page { size: A4 portrait; margin: 9mm; }
  [data-testid="stSidebar"], [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
  .no-print, [data-testid="stSelectbox"], [data-testid="stExpander"], [data-testid="stCaptionContainer"] .no-print { display: none !important; }
  html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stMainBlockContainer"] {
    height: auto !important; overflow: visible !important; position: static !important; }
  [data-testid="stMainBlockContainer"] { padding: 0 !important; max-width: 100% !important; }
  [data-testid="stMain"] { width: 100% !important; margin: 0 !important; }
  * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .sc-card { break-inside: avoid; }
}
</style>""", unsafe_allow_html=True)

st.title("Company health scorecard")
sc = query("SELECT * FROM metrics.t15_scorecard ORDER BY month, kpi_order")
months = sorted(sc.month.dt.date.unique())
choice = st.selectbox("Month", months[::-1], format_func=fmt_month)
kpis = sc.drop_duplicates("kpi_order")[["kpi_order", "kpi", "metric_id", "source_view", "page", "unit"]].sort_values("kpi_order")
now = kpis.merge(sc[sc.month.dt.date == choice].drop(columns=["kpi", "metric_id", "source_view", "page", "unit"]),
                 on="kpi_order", how="left")


def show(v, unit):
    if pd.isna(v):
        return "n/a"
    return {"inr": fmt_inr(v), "pct": f"{v:.2f}%", "days": f"{v:.1f} days"}[unit]


count = now.status.value_counts()
g, a, r, n = (int(count.get(s, 0)) for s in ["Green", "Amber", "Red", "No target"])
st.subheader(f"{fmt_month(pd.Timestamp(choice))}: {g} green, {a} amber, {r} red, {n} with no official target")

for start in (0, 4):
    cols = st.columns(4)
    for col, (_, k) in zip(cols, now.iloc[start:start + 4].iterrows()):
        with col.container(border=True):
            status = k.status if isinstance(k.status, str) else "No target"
            icon = STATUS.get(status, STATUS["No target"])[1]
            st.markdown(f"**{k.kpi}**")
            st.markdown(f"<div class='sc-card' style='font-size:1.55rem;font-weight:600;line-height:1.3'>{show(k.value, k.unit)}</div>",
                        unsafe_allow_html=True)
            st.markdown(f"{icon} {status}  \nTarget: {show(k.target, k.unit) if pd.notna(k.target) else 'none set'}  \n"
                        f"Trend: {ARROW.get(k.trend, '–')}  \n"
                        f"Last month: {show(k.previous_value, k.unit)}")
            st.caption(f"{k.metric_id} · `{k.source_view.replace('metrics.', '')}`")
            path, label = PAGES[k.page]
            st.page_link(path, label=label, icon="🔎")

st.caption("Status rules are the written tolerances from Task 10 (table on the Budget page). Targets come from kpi_targets and the payroll "
           "budget. Revenue, margin and DSO have no official target, so no colour is shown. Trend compares with the previous month.")

with st.expander("Why these 8 KPIs"):
    st.markdown("""
| KPI | Why a founder needs it |
|---|---|
| Revenue | Is the business growing? |
| Operating margin | Does that growth make money? |
| Days sales outstanding | Is the profit turning into cash, or is it stuck with clients? |
| Payroll cost vs budget | Payroll is over 80% of all cost, so it is the main thing leaders control. |
| Attendance rate | Are people here, and is the delivery capacity we pay for really available? |
| Overtime share | Is the team being stretched in a way that costs money and risks burnout? |
| Monthly attrition | Are we keeping the people the business depends on? |
| Task completion | Is the work we plan actually getting delivered? |
""")

with st.expander("Trace every number"):
    t = now[["kpi", "metric_id", "source_view", "value", "target", "status", "trend"]]
    st.dataframe(t, hide_index=True, use_container_width=True)

with st.expander("Think for yourself: you may only show 5 KPIs. Which 3 do you remove?"):
    st.markdown("""
I keep **operating margin, DSO, payroll cost vs budget, monthly attrition and revenue**: two for money earned, one for cash, one for the
largest cost, one for people. I remove:
1. **Attendance rate:** it is stable and has few reds. When it matters, it shows up in delivery and on the Attendance page.
2. **Overtime share:** a very small part of cost (about 0.35%), and only some roles earn it.
3. **Task completion:** it comes from a sample feed until the live board is ready, so it is the least reliable number here.

The removed three stay on their detail pages, so nothing is lost; they just do not need a founder's two minutes.
""")
