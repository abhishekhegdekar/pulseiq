"""PulseIQ - home page (opened by app.py)."""
import streamlit as st

from dashboard.db import query

st.title("PulseIQ")
st.caption("Workforce analytics for Zenith Nova Technologies (fictional training data, cut-off 30 Sep 2026)")

st.markdown(
    "Every number in this app comes from the **governed metric layer** (`metrics.*` views): "
    "one definition per metric, built on a validated warehouse, with groups under the minimum "
    "size hidden. Open a page from the sidebar."
)

st.page_link("pages/1_Workforce_and_Headcount.py", label="Open: Workforce and headcount", icon="👥")
st.page_link("pages/2_Attendance_and_Leave.py", label="Open: Attendance and leave", icon="🗓️")
st.page_link("pages/3_Attrition.py", label="Open: Attrition", icon="🚪")
st.page_link("pages/4_Team_Productivity.py", label="Open: Team productivity", icon="🧩")
st.page_link("pages/5_Payroll_Cost.py", label="Open: Payroll cost", icon="💰")
st.page_link("pages/6_Budget_and_KPIs.py", label="Open: Budget and KPI targets", icon="🎯")
st.page_link("pages/7_Profit_and_Loss.py", label="Open: Profit and loss", icon="📈")
st.page_link("pages/8_Receivables_and_Cash.py", label="Open: Receivables and cash", icon="🏦")
st.page_link("pages/9_Department_Impact.py", label="Open: Department impact", icon="🏢")
st.page_link("pages/10_AI_Signals.py", label="Open: AI signals", icon="🤖")
st.page_link("pages/11_Executive_Scorecard.py", label="Open: Executive scorecard", icon="🧭")

st.subheader("Data quality of the latest load")
dq = query("SELECT check_id, check_name, severity, action, bad_rows, status FROM dq.v_dq_latest")
passed = int((dq.status == "PASS").sum())
c1, c2, c3 = st.columns(3)
c1.metric("Checks run", len(dq))
c2.metric("Passed", passed)
c3.metric("Blocking failures", int(((dq.status == "FAIL") & (dq.action == "BLOCK")).sum()))
st.caption("Failing checks with action EXCLUDE_ROWS have their bad rows left out of every metric. "
           "ALERT and WARN failures are reported to the data owner.")
st.dataframe(dq, hide_index=True, use_container_width=True, height=36 * (len(dq) + 1) + 3)
