"""PulseIQ - home page (opened by app.py). The landing page a stranger sees first: the headline numbers, where to go
next and how fresh the data is (Task 17)."""
import pandas as pd
import streamlit as st

from dashboard.db import query
from dashboard.style import fmt_inr, fmt_month

stamp = query("SELECT cutoff_date, last_report_month FROM metrics.t16_report_stamp").iloc[0]
cutoff = pd.Timestamp(stamp.cutoff_date)
month = pd.Timestamp(stamp.last_report_month).date()

st.title("PulseIQ")
st.caption(f"Workforce, payroll and finance analytics for Zenith Nova Technologies · fictional training data · "
           f"data cut-off {cutoff:%d %b %Y}")

# ------------------------------------------------------------------ headline numbers for the latest complete month
hc = query("SELECT headcount FROM metrics.m01_headcount_company WHERE month = ?", (month,))
pay = query("SELECT employer_cost FROM metrics.t09_payroll_company_month WHERE month = ?", (month,))
rev = query("SELECT revenue, margin_pct FROM metrics.t11_pnl_month WHERE month = ?", (month,))
att = query("SELECT attrition_rate_12m_pct FROM metrics.m05_attrition_rate_rolling_12m_company WHERE month = ?", (month,))

st.subheader(f"{fmt_month(month)} at a glance")
k = st.columns(4)
k[0].metric("Headcount (month end)", f"{int(hc.headcount.iloc[0]):,}" if len(hc) else "–",
            help="Active employees on the last day of the month (M01). Detail: Workforce and headcount.")
k[1].metric("Payroll cost", fmt_inr(pay.employer_cost.iloc[0]) if len(pay) else "–",
            help="Employer cost of all payslips in the month (M09). Detail: Payroll cost.")
k[2].metric("Revenue", fmt_inr(rev.revenue.iloc[0]) if len(rev) else "–",
            delta=f"margin {rev.margin_pct.iloc[0]:.1f}%" if len(rev) else None, delta_color="off",
            help="Income from clients in the month (M16). Detail: Profit and loss.")
k[3].metric("Attrition, last 12 months", f"{att.attrition_rate_12m_pct.iloc[0]:.1f}%" if len(att) else "–",
            help="Exits in the last 12 months / average headcount (M05). Detail: Attrition.")

st.markdown(
    "Every number here comes from the **governed metric layer** (`metrics.*` views): one definition per metric, built "
    "on a validated warehouse, with groups under the minimum size hidden.")

# ------------------------------------------------------------------ where to go
st.subheader("Where to start")
c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("**For leaders**")
    st.page_link("pages/11_Executive_Scorecard.py", label="Executive scorecard: 8 KPIs vs target", icon="🧭")
    st.page_link("pages/7_Profit_and_Loss.py", label="Profit and loss", icon="📈")
    st.page_link("pages/8_Receivables_and_Cash.py", label="Receivables and cash", icon="🏦")
with c2:
    st.markdown("**People**")
    st.page_link("pages/1_Workforce_and_Headcount.py", label="Workforce and headcount", icon="👥")
    st.page_link("pages/2_Attendance_and_Leave.py", label="Attendance and leave", icon="🗓️")
    st.page_link("pages/3_Attrition.py", label="Attrition", icon="🚪")
    st.page_link("pages/4_Team_Productivity.py", label="Team productivity", icon="🧩")
with c3:
    st.markdown("**Money and insight**")
    st.page_link("pages/5_Payroll_Cost.py", label="Payroll cost", icon="💰")
    st.page_link("pages/6_Budget_and_KPIs.py", label="Budget and KPI targets", icon="🎯")
    st.page_link("pages/9_Department_Impact.py", label="Department impact", icon="🏢")
    st.page_link("pages/10_AI_Signals.py", label="AI signals", icon="🤖")
    st.page_link("pages/12_KPI_Explorer.py", label="KPI explorer (self-service)", icon="🔎")

# ------------------------------------------------------------------ data quality
st.subheader("Data quality of the latest load")
dq = query("SELECT check_id, check_name, severity, action, bad_rows, status FROM dq.v_dq_latest ORDER BY check_id")
passed = int((dq.status == "PASS").sum())
c1, c2, c3 = st.columns(3)
c1.metric("Checks run", len(dq))
c2.metric("Passed", passed)
c3.metric("Blocking failures", int(((dq.status == "FAIL") & (dq.action == "BLOCK")).sum()))
st.caption("Failing checks with action EXCLUDE_ROWS have their bad rows left out of every metric. "
           "ALERT and WARN failures are reported to the data owner.")
st.dataframe(dq, hide_index=True, width="stretch", height=36 * (len(dq) + 1) + 3)
