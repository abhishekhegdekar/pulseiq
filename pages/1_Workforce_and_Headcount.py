"""Task 5 (PQ-05) - Workforce and headcount.

The five CEO questions this page answers (docs/ceo_questions.md):
  1. How many people do we have now, and is that growing or shrinking?
  2. How many people joined and how many left, and how fast are we losing people?
  3. Which departments are biggest?
  4. In which kind of city do our people work?
  5. How do they work: office, hybrid or remote?

Reads ONLY metric views (dashboard/db.py refuses anything else).
"""
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import BLUE, GREY, LAYOUT, ORANGE, PLOTLY_CONFIG, fmt_month

st.title("Workforce and headcount")

# ------------------------------------------------------------------ filters (one row, above the charts)
months = query("SELECT DISTINCT month FROM metrics.m01_headcount_company ORDER BY month").month.dt.date.tolist()
depts = query("SELECT DISTINCT department_id, department_name FROM metrics.m01_headcount ORDER BY department_name")

f1, f2 = st.columns([2, 3])
picked = f1.multiselect("Department", depts.department_name.tolist(), placeholder="All departments")
start, end = f2.select_slider("Months", options=months, value=(months[-12], months[-1]), format_func=fmt_month)
if start == end:
    st.warning("Pick a range of at least two months.")
    st.stop()

all_depts = len(picked) == 0
ids = tuple(depts[depts.department_name.isin(picked)].department_id) if picked else tuple(depts.department_id)
in_list = ", ".join("?" for _ in ids)
scope = "the whole company" if all_depts else ", ".join(picked)

# ------------------------------------------------------------------ data (company views when nothing is filtered)
if all_depts:
    trend = query("SELECT month, headcount FROM metrics.m01_headcount_company WHERE month BETWEEN ? AND ? ORDER BY month",
                  (start, end))
    flows = query("SELECT month, hires, exits FROM metrics.m02_m03_hires_exits_company WHERE month BETWEEN ? AND ? "
                  "ORDER BY month", (start, end))
    attr = query("SELECT attrition_rate_12m_pct FROM metrics.m05_attrition_rate_rolling_12m_company WHERE month = ?", (end,))
    attr12 = float(attr.iloc[0, 0]) if len(attr) else None
    tier = query("SELECT city_tier, headcount FROM metrics.m01_headcount_by_location_tier_company WHERE month = ?", (end,))
    mode = query("SELECT work_mode, headcount FROM metrics.m01_headcount_by_work_mode_company WHERE month = ?", (end,))
else:
    trend = query(f"""SELECT month, SUM(headcount) AS headcount FROM metrics.m01_headcount
                      WHERE month BETWEEN ? AND ? AND department_id IN ({in_list}) GROUP BY 1 ORDER BY 1""",
                  (start, end, *ids))
    flows = query(f"""SELECT h.month, SUM(h.hires) AS hires, SUM(x.exits) AS exits
                      FROM metrics.m02_hires h JOIN metrics.m03_exits x USING (month, department_id)
                      WHERE h.month BETWEEN ? AND ? AND h.department_id IN ({in_list}) GROUP BY 1 ORDER BY 1""",
                  (start, end, *ids))
    a = query(f"""SELECT SUM(exits_12m) AS e, SUM(avg_headcount_12m) AS h FROM metrics.m05_attrition_rate_rolling_12m
                  WHERE month = ? AND department_id IN ({in_list})""", (end, *ids))
    attr12 = round(100 * a.e[0] / a.h[0], 2) if a.h[0] else None   # pooled: total leavers / total average headcount
    tier = query(f"""SELECT city_tier, SUM(headcount) AS headcount FROM metrics.m01_headcount_by_location_tier
                     WHERE month = ? AND department_id IN ({in_list}) GROUP BY 1""", (end, *ids))
    mode = query(f"""SELECT work_mode, SUM(headcount) AS headcount FROM metrics.m01_headcount_by_work_mode
                     WHERE month = ? AND department_id IN ({in_list}) GROUP BY 1""", (end, *ids))
dept_end = query(f"""SELECT department_name, headcount FROM metrics.m01_headcount
                     WHERE month = ? AND department_id IN ({in_list}) ORDER BY headcount""", (end, *ids))

# Baseline = headcount at the end of the month BEFORE the range, so that
# change in headcount = hires - exits (+ transfers) of the months shown.
i = months.index(start)
base_month = months[i - 1] if i > 0 else start
if all_depts:
    base = query("SELECT headcount FROM metrics.m01_headcount_company WHERE month = ?", (base_month,))
else:
    base = query(f"""SELECT SUM(headcount) AS headcount FROM metrics.m01_headcount
                     WHERE month = ? AND department_id IN ({in_list})""", (base_month, *ids))
hc_start, hc_end = int(base.headcount.iloc[0]), int(trend.headcount.iloc[-1])
base_label = f"end of {fmt_month(base_month)}"
change = hc_end - hc_start
change_pct = 100 * change / hc_start if hc_start else 0
hires, exits = int(flows.hires.sum()), int(flows.exits.sum())

# ------------------------------------------------------------------ KPI cards
k1, k2, k3, k4 = st.columns(4)
k1.metric(f"Headcount, {fmt_month(end)}", f"{hc_end:,}", f"{change:+,} since {base_label}")
k2.metric("Hires in period", f"{hires:,}")
k3.metric("Exits in period", f"{exits:,}")
k4.metric("Attrition, last 12 months", f"{attr12:.1f}%" if attr12 is not None else "n/a",
          help="M05: leavers in the last 12 months / average headcount over those months x 100")
st.caption(f"Showing {scope}, {fmt_month(start)} to {fmt_month(end)}. "
           "Departments or groups under 5 people are hidden (privacy rule), so Executive Office is not listed "
           "on its own but is included in company totals.")

# ------------------------------------------------------------------ 1. headcount trend
verb = "grew" if change > 0 else ("fell" if change < 0 else "stayed flat")
st.subheader(f"Headcount {verb} {abs(change_pct):.1f}% between {base_label} and {fmt_month(end)}")
fig = go.Figure(go.Scatter(x=trend.month, y=trend.headcount, mode="lines+markers",
                           line=dict(color=BLUE, width=2), marker=dict(size=8, color=BLUE),
                           hovertemplate="%{x|%b %Y}: %{y:,} people<extra></extra>"))
fig.update_layout(**LAYOUT)
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
peak = trend.loc[trend.headcount.idxmax()]
st.markdown(f"**Insight:** {scope[0].upper() + scope[1:]} went from **{hc_start:,}** people at the {base_label} to "
            f"**{hc_end:,}** in {fmt_month(end)} ({change:+,}). The highest point in the period was **{int(peak.headcount):,}** "
            f"in {fmt_month(peak.month)}.")

left, right = st.columns(2)

# ------------------------------------------------------------------ 2. hires vs exits
with left:
    net = hires - exits
    st.subheader(f"{hires} people joined and {exits} left: net {net:+}")
    fig = go.Figure([
        go.Bar(x=flows.month, y=flows.hires, name="Hires", marker_color=BLUE,
               hovertemplate="%{x|%b %Y}: %{y} hires<extra></extra>"),
        go.Bar(x=flows.month, y=flows.exits, name="Exits", marker_color=ORANGE,
               hovertemplate="%{x|%b %Y}: %{y} exits<extra></extra>"),
    ])
    fig.update_layout(**{**LAYOUT, "showlegend": True, "barmode": "group", "bargap": 0.3,
                         "legend": dict(orientation="h", y=1.08, x=0)})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    ratio = f"{hires / exits:.1f} hires for every exit" if exits else "no exits at all"
    st.markdown(f"**Insight:** {ratio}; {attr12:.1f}% of people left over the last 12 months."
                if attr12 is not None else f"**Insight:** {ratio}.")

# ------------------------------------------------------------------ 3. departments
with right:
    top = dept_end.iloc[-1]
    share = 100 * top.headcount / dept_end.headcount.sum()
    if len(dept_end) == 1:
        st.subheader(f"{top.department_name} has {int(top.headcount)} people in {fmt_month(end)}")
    else:
        st.subheader(f"{top.department_name} is the largest department: {share:.0f}% of people")
    colors = [BLUE if n == top.department_name else GREY for n in dept_end.department_name]
    fig = go.Figure(go.Bar(x=dept_end.headcount, y=dept_end.department_name, orientation="h", marker_color=colors,
                           text=dept_end.headcount, textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: %{x} people<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "height": max(220, 34 * len(dept_end))})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown(f"**Insight:** {top.department_name} has **{int(top.headcount)}** of the "
                f"**{int(dept_end.headcount.sum())}** people shown in {fmt_month(end)}.")

left, right = st.columns(2)


def share_bar(df, label_col, title_fn, insight_fn):
    df = df.sort_values("headcount", ascending=False).reset_index(drop=True)
    total = df.headcount.sum()
    df["pct"] = 100 * df.headcount / total
    lead = df.iloc[0]
    st.subheader(title_fn(lead))
    colors = [BLUE if i == 0 else GREY for i in range(len(df))]
    fig = go.Figure(go.Bar(x=df[label_col], y=df.headcount, marker_color=colors,
                           text=[f"{p:.0f}%" for p in df.pct], textposition="outside", cliponaxis=False,
                           hovertemplate="%{x}: %{y} people<extra></extra>"))
    fig.update_layout(**LAYOUT)
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown(insight_fn(lead, total))


# ------------------------------------------------------------------ 4. location tier
with left:
    share_bar(tier, "city_tier",
              lambda r: f"{r.pct:.0f}% of people work in {r.city_tier} cities",
              lambda r, t: f"**Insight:** {int(r.headcount)} of {int(t)} people are in {r.city_tier} cities "
                           f"in {fmt_month(end)}.")

# ------------------------------------------------------------------ 5. work mode
with right:
    share_bar(mode, "work_mode",
              lambda r: f"{r.work_mode} is the most common way of working: {r.pct:.0f}%",
              lambda r, t: f"**Insight:** {int(r.headcount)} of {int(t)} people work {r.work_mode.lower()} "
                           f"in {fmt_month(end)}.")

if not all_depts and tier.headcount.sum() < hc_end:
    st.caption(f"Tier and work-mode charts show {int(tier.headcount.sum())} of {hc_end} people: "
               "cells under 5 people are hidden.")

with st.expander("Where these numbers come from"):
    st.markdown("""
| Chart | Metric view |
|---|---|
| Headcount cards and trend | `metrics.m01_headcount_company` / `metrics.m01_headcount` |
| Hires and exits | `metrics.m02_m03_hires_exits_company` / `metrics.m02_hires`, `metrics.m03_exits` |
| Attrition, last 12 months | `metrics.m05_attrition_rate_rolling_12m(_company)` |
| Departments | `metrics.m01_headcount` |
| Location tier | `metrics.m01_headcount_by_location_tier(_company)` |
| Work mode | `metrics.m01_headcount_by_work_mode(_company)` |
""")
