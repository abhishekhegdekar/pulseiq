"""PulseIQ web app.   Start it from the repository folder with:   streamlit run app.py

app.py sets up the page, the grouped menu and the sidebar freshness statement shown on every page.
Each page is its own file:  views/home.py and pages/1_... to pages/12_...
"""
import pandas as pd
import streamlit as st

from dashboard.db import is_public_release, query

st.set_page_config(page_title="PulseIQ", page_icon="📊", layout="wide")

nav = st.navigation({
    "Start": [
        st.Page("views/home.py", title="Home", icon="🏠", default=True),
        st.Page("pages/11_Executive_Scorecard.py", title="Executive scorecard", icon="🧭", url_path="scorecard"),
    ],
    "People": [
        st.Page("pages/1_Workforce_and_Headcount.py", title="Workforce and headcount", icon="👥", url_path="workforce"),
        st.Page("pages/2_Attendance_and_Leave.py", title="Attendance and leave", icon="🗓️", url_path="attendance"),
        st.Page("pages/3_Attrition.py", title="Attrition", icon="🚪", url_path="attrition"),
        st.Page("pages/4_Team_Productivity.py", title="Team productivity", icon="🧩", url_path="teams"),
    ],
    "Money": [
        st.Page("pages/5_Payroll_Cost.py", title="Payroll cost", icon="💰", url_path="payroll"),
        st.Page("pages/6_Budget_and_KPIs.py", title="Budget and KPI targets", icon="🎯", url_path="budget"),
        st.Page("pages/7_Profit_and_Loss.py", title="Profit and loss", icon="📈", url_path="pnl"),
        st.Page("pages/8_Receivables_and_Cash.py", title="Receivables and cash", icon="🏦", url_path="cash"),
    ],
    "Insight": [
        st.Page("pages/9_Department_Impact.py", title="Department impact", icon="🏢", url_path="departments"),
        st.Page("pages/10_AI_Signals.py", title="AI signals", icon="🤖", url_path="ai"),
        st.Page("pages/12_KPI_Explorer.py", title="KPI explorer", icon="🔎", url_path="explorer"),
    ],
})

# ------------------------------------------------------------------ freshness statement, on every page (Tasks 17 and 19)
try:
    s = query("SELECT cutoff_date, loaded_at, checks_run, checks_passed, blocking_failures FROM metrics.t16_report_stamp").iloc[0]
    st.sidebar.markdown(
        f"**Data cut-off:** {pd.Timestamp(s.cutoff_date):%d %b %Y}  \n"
        f"**Last loaded:** {pd.Timestamp(s.loaded_at):%d %b %Y %H:%M} UTC  \n"
        f"**Quality checks:** {int(s.checks_run)} run, {int(s.blocking_failures)} blocking")
    st.sidebar.caption(
        ("Public release: aggregates only, refreshed daily at 06:15 India time when the data changes. "
         if is_public_release() else "Local warehouse. ")
        + "Fictional training data (Zenith Nova Technologies). Groups under the minimum size are hidden; where one "
          "hidden group could be worked out by subtraction, a second is hidden too.")
except Exception:      # the stamp is optional for the menu: a page still opens if it is missing
    pass

nav.run()
