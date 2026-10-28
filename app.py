"""PulseIQ web app.   Start it from the repository folder with:   streamlit run app.py

app.py only sets up the page and the menu. Each page is its own file:
  views/home.py                         - overview and data-quality status
  pages/1_Workforce_and_Headcount.py    - Task 5 dashboard
Later phases add more files to pages/ and one line each to the list below.
"""
import streamlit as st

st.set_page_config(page_title="PulseIQ", page_icon="📊", layout="wide")

nav = st.navigation([
    st.Page("views/home.py", title="Home", icon="🏠", default=True),
    st.Page("pages/1_Workforce_and_Headcount.py", title="Workforce and headcount", icon="👥", url_path="workforce"),
    st.Page("pages/2_Attendance_and_Leave.py", title="Attendance and leave", icon="🗓️", url_path="attendance"),
    st.Page("pages/3_Attrition.py", title="Attrition", icon="🚪", url_path="attrition"),
    st.Page("pages/4_Team_Productivity.py", title="Team productivity", icon="🧩", url_path="teams"),
    st.Page("pages/5_Payroll_Cost.py", title="Payroll cost", icon="💰", url_path="payroll"),
    st.Page("pages/6_Budget_and_KPIs.py", title="Budget and KPI targets", icon="🎯", url_path="budget"),
])
nav.run()
