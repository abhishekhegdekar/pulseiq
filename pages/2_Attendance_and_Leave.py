"""Task 6 (PQ-06) - Attendance and leave trends.

Questions this page answers
  1. What share of working days are people actually present, month by month and by department?
  2. Are late arrivals or overtime moving?
  3. What kind of leave do people take, and when?
  4. When attendance dips, is it a holiday / leave effect or a real problem - and which department explains it?

Every rate is divided by SCHEDULED working days (weekends and public holidays are not in the denominator).
Reads ONLY metric views (dashboard/db.py refuses anything else).
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import (BAND, BLUE, CATEGORICAL, GREY, LAYOUT, ORANGE, PLOTLY_CONFIG, SEQUENTIAL_BLUE,
                             fmt_month, fmt_pct)

st.title("Attendance and leave")

# ------------------------------------------------------------------ filters
cal = query("SELECT * FROM metrics.t06_calendar_month ORDER BY month")
months = cal.month.dt.date.tolist()
depts = query("SELECT DISTINCT department_id, department_name FROM metrics.t06_attendance_dept_month "
              "ORDER BY department_name")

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

# ------------------------------------------------------------------ data
SUMS = """SUM(employees) AS employees, SUM(scheduled_days) AS scheduled_days, SUM(present_days) AS present_days,
          SUM(half_days_unpaid) AS half_days_unpaid, SUM(paid_leave_days) AS paid_leave_days,
          SUM(unpaid_absence_days) AS unpaid_absence_days, SUM(late_arrivals) AS late_arrivals,
          SUM(overtime_hours) AS overtime_hours, SUM(employees_with_overtime) AS employees_with_overtime"""
if all_depts:
    m = query(f"SELECT month, {SUMS} FROM metrics.t06_attendance_company_month "
              "WHERE month BETWEEN ? AND ? GROUP BY 1 ORDER BY 1", (start, end))
    leave = query("SELECT month, leave_group, leave_days FROM metrics.t06_leave_days_by_type_company "
                  "WHERE month BETWEEN ? AND ?", (start, end))
else:
    m = query(f"SELECT month, {SUMS} FROM metrics.t06_attendance_dept_month "
              f"WHERE month BETWEEN ? AND ? AND department_id IN ({in_list}) GROUP BY 1 ORDER BY 1",
              (start, end, *ids))
    leave = query(f"""SELECT month, leave_group, SUM(leave_days) AS leave_days FROM metrics.t06_leave_days_by_type
                      WHERE month BETWEEN ? AND ? AND department_id IN ({in_list}) GROUP BY 1, 2""",
                  (start, end, *ids))
heat = query(f"""SELECT month, department_name, attendance_rate, employees FROM metrics.t06_attendance_dept_month
                 WHERE month BETWEEN ? AND ? AND department_id IN ({in_list})""", (start, end, *ids))

# rates are re-calculated from the summed ingredients (never an average of percentages)
m["attendance_rate"] = (m.present_days + 0.5 * m.half_days_unpaid) / m.scheduled_days
m["late_rate"] = m.late_arrivals / m.present_days
m["ot_per_emp"] = m.overtime_hours / m.employees
m["leave_share"] = m.paid_leave_days / m.scheduled_days
m = m.merge(cal, on="month")
tot = m[["scheduled_days", "present_days", "half_days_unpaid", "late_arrivals", "overtime_hours", "employees",
         "paid_leave_days"]].sum()
rate = (tot.present_days + 0.5 * tot.half_days_unpaid) / tot.scheduled_days
target = 0.94   # attendance_rate_target in kpi_targets (same for every department and month)

# ------------------------------------------------------------------ KPI cards
k1, k2, k3, k4 = st.columns(4)
k1.metric("Attendance rate", fmt_pct(rate), f"{100 * (rate - target):+.1f} pts vs 94% target",
          help="M13: (present days + 0.5 x unpaid half days) / scheduled working days. Paid leave counts as not present.")
k2.metric("Late arrivals", fmt_pct(tot.late_arrivals / tot.present_days),
          help="M14: late check-ins per present day")
k3.metric("Overtime per person", f"{tot.overtime_hours / tot.employees:.1f} h / month",
          help="Overtime hours / person-months. Only overtime-eligible roles can earn overtime.")
k4.metric("Paid leave", fmt_pct(tot.paid_leave_days / tot.scheduled_days), help="Paid leave days / scheduled days")
st.caption(f"Showing {scope}, {fmt_month(start)} to {fmt_month(end)}. Departments under 5 people are hidden "
           "(Executive Office is only inside company totals).")

# ------------------------------------------------------------------ 1. attendance trend with holidays marked
low = m.loc[m.attendance_rate.idxmin()]
high = m.loc[m.attendance_rate.idxmax()]
st.subheader(f"Attendance was lowest in {fmt_month(low.month)} ({fmt_pct(low.attendance_rate)}) "
             f"and highest in {fmt_month(high.month)} ({fmt_pct(high.attendance_rate)})")
fig = go.Figure()
for _, r in m[m.weekday_holidays > 0].iterrows():   # shade months that contain public holidays
    x0 = r.month - pd.Timedelta(days=14)
    fig.add_vrect(x0=x0, x1=x0 + pd.Timedelta(days=28), fillcolor=BAND, line_width=0, layer="below")
    label = f"{int(r.weekday_holidays)}H" + ("+LW" if r.long_weekends else "")
    fig.add_annotation(x=r.month, y=1, yref="paper", text=label, showarrow=False, font=dict(size=10, color="#898781"),
                       yanchor="bottom")
fig.add_hline(y=target, line=dict(color=GREY, width=1, dash="dot"),
              annotation_text="target 94%", annotation_position="bottom right", annotation_font_color="#898781")
colors = [ORANGE if r == low.attendance_rate else BLUE for r in m.attendance_rate]
fig.add_trace(go.Scatter(
    x=m.month, y=m.attendance_rate, mode="lines+markers", line=dict(color=BLUE, width=2),
    marker=dict(size=8, color=colors),
    customdata=m[["working_days", "holiday_dates", "paid_leave_days"]],
    hovertemplate="%{x|%b %Y}: %{y:.1%} present<br>%{customdata[0]} working days"
                  "<br>holidays: %{customdata[1]}<br>paid leave: %{customdata[2]:,.0f} days<extra></extra>"))
fig.update_layout(**{**LAYOUT, "margin": dict(l=8, r=8, t=24, b=8)}, yaxis_tickformat=".1%")
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
below = int((m.attendance_rate < target).sum())
st.markdown(f"**Insight:** attendance stayed between **{fmt_pct(low.attendance_rate)}** and "
            f"**{fmt_pct(high.attendance_rate)}**; it was under the 94% target in **{below} of {len(m)}** months. "
            "Grey bands mark months with public holidays (2H = two weekday holidays, LW = a long weekend). Holidays are already removed "
            "from scheduled days, so they do not lower the rate by themselves; the leave people take around them does.")

# ------------------------------------------------------------------ 2. heatmap department x month
if heat.department_name.nunique() > 1:
    pv = heat.pivot(index="department_name", columns="month", values="attendance_rate")
    pv = pv.loc[pv.mean(axis=1).sort_values().index]
    worst = heat.loc[heat.attendance_rate.idxmin()]
    st.subheader(f"Lowest department-month: {worst.department_name}, {fmt_month(worst.month)} "
                 f"({fmt_pct(worst.attendance_rate)})")
    fig = go.Figure(go.Heatmap(
        z=pv.values, x=pv.columns, y=pv.index, zmin=0.80, zmax=1.0,
        colorscale=[[i / (len(SEQUENTIAL_BLUE) - 1), c] for i, c in enumerate(SEQUENTIAL_BLUE)],
        xgap=2, ygap=2, colorbar=dict(tickformat=".0%", thickness=10, len=0.8),
        hovertemplate="%{y}, %{x|%b %Y}: %{z:.1%}<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "height": max(260, 30 * len(pv) + 60), "yaxis": dict(title=None)})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown("**How to read it:** darker = more people present (scale starts at 80%). A pale cell is a dip; "
                "a pale *row* is a department that is lower all the time. Lowest at the top.")

left, right = st.columns(2)

# ------------------------------------------------------------------ 3. late arrivals
with left:
    lw = m.loc[m.late_rate.idxmax()]
    st.subheader(f"Late arrivals peaked at {fmt_pct(lw.late_rate)} of present days in {fmt_month(lw.month)}")
    fig = go.Figure(go.Scatter(x=m.month, y=m.late_rate, mode="lines+markers", line=dict(color=BLUE, width=2),
                               marker=dict(size=8, color=[ORANGE if v == lw.late_rate else BLUE for v in m.late_rate]),
                               hovertemplate="%{x|%b %Y}: %{y:.1%} late<extra></extra>"))
    fig.update_layout(**LAYOUT, yaxis_tickformat=".1%")
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown(f"**Insight:** {fmt_pct(m.late_rate.min())} to {fmt_pct(m.late_rate.max())} of present days start "
                f"late: a narrow band, so lateness is steady rather than a growing habit.")

# ------------------------------------------------------------------ 4. overtime
with right:
    ow = m.loc[m.ot_per_emp.idxmax()]
    if tot.overtime_hours == 0:
        st.subheader("No overtime in the departments shown")
        st.markdown("Only overtime-eligible roles (Customer Support, HR, Operations & IT, Finance) earn overtime.")
    else:
        st.subheader(f"Overtime peaked at {ow.ot_per_emp:.1f} h per person in {fmt_month(ow.month)}")
        fig = go.Figure(go.Bar(x=m.month, y=m.ot_per_emp,
                               marker_color=[ORANGE if v == ow.ot_per_emp else BLUE for v in m.ot_per_emp],
                               hovertemplate="%{x|%b %Y}: %{y:.2f} h per person<extra></extra>"))
        fig.update_layout(**{**LAYOUT, "bargap": 0.35})
        st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
        st.markdown(f"**Insight:** {int(tot.overtime_hours):,} overtime hours in the period, "
                    f"{ow.ot_per_emp / (tot.overtime_hours / tot.employees):.1f}x the period average in the peak month.")

# ------------------------------------------------------------------ 5. leave by type
ORDER = ["Earned", "Casual", "Sick", "Special leave", "Loss of pay"]
lv = leave.pivot_table(index="month", columns="leave_group", values="leave_days", aggfunc="sum").reindex(
    columns=ORDER).fillna(0)
lv_tot = lv.sum()
top_type = lv_tot.idxmax()
st.subheader(f"{top_type} leave is the biggest type: {100 * lv_tot[top_type] / lv_tot.sum():.0f}% of "
             f"{int(lv_tot.sum()):,} approved leave days")
fig = go.Figure([go.Bar(x=lv.index, y=lv[c], name=c, marker_color=CATEGORICAL[i],
                        marker_line=dict(color="#fcfcfb", width=1),
                        hovertemplate="%{x|%b %Y}: %{y:,.0f} " + c.lower() + " days<extra></extra>")
                 for i, c in enumerate(ORDER)])
fig.update_layout(**{**LAYOUT, "barmode": "stack", "bargap": 0.3, "showlegend": True,
                     "legend": dict(orientation="h", y=1.1, x=0, traceorder="normal")})
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
peak_m = lv.sum(axis=1).idxmax()
st.markdown(f"**Insight:** the busiest leave month was **{fmt_month(peak_m)}** ({int(lv.loc[peak_m].sum()):,} days, "
            f"of which {int(lv.loc[peak_m, 'Earned']):,} earned leave). Leave is counted on the working days it "
            "covers, approved requests only. *Special leave* groups maternity and bereavement leave so that no "
            "single person's reason can be read from a small department.")

# ------------------------------------------------------------------ 6. which department explains a dip?
st.divider()
st.subheader("A dip: which department explains it?")
st.markdown("Pick a month. Each department is compared with **its own average** over the months selected above. "
            "*Contribution* = share of the company's working days × change in that department's rate, so it shows "
            "how many points of the company dip each department is responsible for.")
dip_month = st.selectbox("Month to explain", options=list(reversed(months)), format_func=fmt_month,
                         index=list(reversed(months)).index(pd.Timestamp("2026-05-01").date())
                         if pd.Timestamp("2026-05-01").date() in months else 0)
d = query("""SELECT month, department_name, scheduled_days, present_days, half_days_unpaid, paid_leave_days
             FROM metrics.t06_attendance_dept_month WHERE month BETWEEN ? AND ?""", (start, end))
c = query("SELECT month, scheduled_days, attendance_rate FROM metrics.t06_attendance_company_month "
          "WHERE month BETWEEN ? AND ?", (start, end))
if pd.Timestamp(dip_month) not in set(d.month):
    st.info("That month is outside the selected range.")
else:
    d["rate"] = (d.present_days + 0.5 * d.half_days_unpaid) / d.scheduled_days
    this = d[d.month == pd.Timestamp(dip_month)].set_index("department_name")
    base = d[d.month != pd.Timestamp(dip_month)].groupby("department_name")[
        ["present_days", "half_days_unpaid", "scheduled_days"]].sum()
    base_rate = (base.present_days + 0.5 * base.half_days_unpaid) / base.scheduled_days
    company_sched = float(c[c.month == pd.Timestamp(dip_month)].scheduled_days.iloc[0])
    t = pd.DataFrame({
        "Share of working days": this.scheduled_days / company_sched,
        "Rate this month": this.rate,
        "Own average": base_rate.reindex(this.index),
    })
    t["Change (pts)"] = 100 * (t["Rate this month"] - t["Own average"])
    t["Contribution to company (pts)"] = t["Share of working days"] * t["Change (pts)"]
    t["Paid leave days"] = this.paid_leave_days
    t = t.sort_values("Contribution to company (pts)")
    cm = c[c.month == pd.Timestamp(dip_month)].attendance_rate.iloc[0]
    cb = c[c.month != pd.Timestamp(dip_month)]
    st.markdown(f"Company in {fmt_month(dip_month)}: **{fmt_pct(cm)}** vs **{fmt_pct(cb.attendance_rate.mean())}** on "
                f"average in the other months. Biggest contributor: **{t.index[0]}** "
                f"({t.iloc[0]['Contribution to company (pts)']:+.2f} pts); biggest own change: "
                f"**{t['Change (pts)'].idxmin()}** ({t['Change (pts)'].min():+.1f} pts).")
    st.dataframe(t.style.format({"Share of working days": "{:.0%}", "Rate this month": "{:.1%}", "Own average": "{:.1%}",
                                 "Change (pts)": "{:+.1f}", "Contribution to company (pts)": "{:+.2f}",
                                 "Paid leave days": "{:,.0f}"}),
                 use_container_width=True)
    st.caption("Check the department with the biggest contribution first (it moves the company number), then the one "
               "with the biggest own change (it may be a local problem hidden by its size).")

# ------------------------------------------------------------------ 7. analyst notes (whole company, fixed period)
st.divider()
st.subheader("Three unusual months, explained")
co = query("SELECT * FROM metrics.t06_attendance_company_month ORDER BY month")
avg = co.attendance_rate.mean()
lc = query("SELECT month, leave_group, leave_days FROM metrics.t06_leave_days_by_type_company")
el = lc[lc.leave_group == "Earned"].set_index("month").leave_days
fin = query("SELECT month, attendance_rate, paid_leave_days, scheduled_days FROM metrics.t06_attendance_dept_month "
            "WHERE department_id = 'D08' ORDER BY month").set_index("month")
otd = query("SELECT month, department_name, overtime_hours_per_employee FROM metrics.t06_attendance_dept_month "
            "WHERE department_id = 'D06'").set_index("month")


def row(mm):
    return co.set_index("month").loc[pd.Timestamp(mm)]


may, jan, dec, jul25 = row("2026-05-01"), row("2026-01-01"), row("2025-12-01"), row("2025-07-01")
fin25 = fin[fin.index < "2026-01-01"].attendance_rate.mean()
fin_low = fin.loc[fin.attendance_rate.idxmin()]
st.markdown(f"""
| Month | What happened | Most likely cause |
|---|---|---|
| **May 2026** | Lowest month: **{fmt_pct(may.attendance_rate)}**, {100 * (may.attendance_rate - avg):+.1f} pts vs the 18-month average of {fmt_pct(avg)} | Paid leave took **{fmt_pct(may.paid_leave_share)}** of working days (July 2025: {fmt_pct(jul25.paid_leave_share)}), with **{int(el[pd.Timestamp('2026-05-01')])}** days of earned leave: summer holidays, plus the 1 May long weekend. A leave effect, not lost discipline: late arrivals were the lowest of the year ({fmt_pct(may.late_arrival_rate)}). |
| **Dec 2025 → Jan 2026** | Jan 2026 fell to **{fmt_pct(jan.attendance_rate)}**; Dec 2025 had the highest overtime (**{dec.overtime_hours_per_employee:.2f} h** per person, company) | Year-end: **{int(el[pd.Timestamp('2025-12-01')])}** and **{int(el[pd.Timestamp('2026-01-01')])}** earned-leave days (the two highest months) around Christmas, New Year and 3 public holidays in January. Customer Support worked **{otd.loc[pd.Timestamp('2025-12-01')].overtime_hours_per_employee:.1f} h** of overtime per person in December to cover. |
| **Finance & Accounts, Apr–Aug 2026** | Fell to **{fmt_pct(fin_low.attendance_rate)}** in {fmt_month(fin_low.name)}, against {fmt_pct(fin25)} on average in 2025 | Two long, planned special leaves (26 weeks each) started in March 2026. Paid leave was {int(fin_low.paid_leave_days)} of {int(fin_low.scheduled_days)} working days in that month. Planned absence in a 16-person team, not a morale problem, but the team is running short: worth temporary cover. |
""")

st.subheader("Three insights")
lva = query("SELECT * FROM metrics.t06_leave_vs_attendance ORDER BY month")
gap = lva.iloc[-1]
same = int((lva.iloc[:-1].gap_days == 0).sum())
q2_25 = co[(co.month >= "2025-04-01") & (co.month <= "2025-06-01")]
q2_26 = co[(co.month >= "2026-04-01") & (co.month <= "2026-06-01")]
r25 = (q2_25.present_days.sum() + 0.5 * q2_25.half_days_unpaid.sum()) / q2_25.scheduled_days.sum()
r26 = (q2_26.present_days.sum() + 0.5 * q2_26.half_days_unpaid.sum()) / q2_26.scheduled_days.sum()
ot_depts = query("""SELECT department_name, SUM(overtime_hours) / SUM(employees) AS h,
                           SUM(employees_with_overtime) / SUM(employees) AS share
                    FROM metrics.t06_attendance_dept_month GROUP BY 1 HAVING SUM(overtime_hours) > 0 ORDER BY h DESC""")
top_ot = ot_depts.iloc[0]
st.markdown(f"""
1. **Attendance is lower this year than last.** April–June 2026 averaged **{fmt_pct(r26)}** against **{fmt_pct(r25)}**
   in April–June 2025 ({100 * (r26 - r25):+.1f} pts), and the company was under the 94% target in
   **{int((co.attendance_rate < target).sum())} of {len(co)}** months. Paid leave, not unpaid absence, explains the gap.
2. **Overtime sits in {len(ot_depts)} departments only.** {top_ot.department_name} averages **{top_ot.h:.1f} h** per person
   per month and **{100 * top_ot.share:.0f}%** of its person-months include overtime; the other departments have none.
3. **Leave approvals lag behind attendance.** In {fmt_month(gap.month)} attendance records
   **{int(gap.attendance_paid_leave_days)}** paid-leave days but only **{int(gap.approved_paid_leave_days)}** are approved;
   **{int(gap.pending_paid_leave_days)}** working days of leave are still *Pending*. In **{same} of the other {len(lva) - 1}** months the two
   sources match exactly.
""")

with st.expander("Rules and where these numbers come from"):
    st.markdown("""
* **Denominator:** scheduled working days per person (weekends and public holidays already removed). Rates are
  re-calculated from summed days whenever departments are combined, never averaged.
* **Attendance rate (M13)** = (present days + 0.5 × unpaid half days) / scheduled days. Paid leave counts as *not present*.
* **Late arrival rate (M14)** = late check-ins / present days.
* **Holidays:** `dim_date.is_holiday` on a weekday. *Long weekend* = holiday on a Monday or Friday.
* **Leave:** approved requests only, spread over the working days they cover. Two requests with swapped dates
  (DQ-C10) are read with the earlier date as start.
* **Excluded rows:** 4 attendance rows recorded after the employee left (DQ-C05) are not counted.
* **Privacy:** groups under 5 people hidden; maternity and bereavement grouped as *Special leave*.

| Chart | Metric view |
|---|---|
| Cards, trend, late, overtime | `metrics.t06_attendance_company_month` / `metrics.t06_attendance_dept_month` |
| Heatmap, dip table | `metrics.t06_attendance_dept_month` |
| Holiday bands | `metrics.t06_calendar_month` |
| Leave by type | `metrics.t06_leave_days_by_type(_company)` |
| Leave vs attendance check | `metrics.t06_leave_vs_attendance` |
""")
    st.dataframe(query("SELECT * FROM metrics.t06_leave_vs_attendance ORDER BY month"), hide_index=True,
                 use_container_width=True)
