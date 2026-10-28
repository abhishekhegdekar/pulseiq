"""Task 7 (PQ-07) - Attrition analytics.

Two clearly separated parts:
  ACTUAL     who left, when, from which department, after how long, and whether they chose to (voluntary)
  PREDICTED  the AI risk feed, shown only by group (never a person), in a section titled 'Predicted, not certain'

Privacy: department-months under 10 people, tenure groups under 5 leavers and risk groups under 10 people are hidden.
Reads ONLY metric views (dashboard/db.py refuses anything else).
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import BLUE, GREY, LAYOUT, ORANGE, PLOTLY_CONFIG, fmt_month

st.title("Attrition")

# ------------------------------------------------------------------ filters
months = query("SELECT month FROM metrics.t07_exits_company_month ORDER BY month").month.dt.date.tolist()
depts = query("SELECT DISTINCT department_id, department_name FROM metrics.t07_exits_dept_month ORDER BY department_name")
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

# ================================================================== ACTUAL
st.header("Actual exits")
if all_depts:
    ex = query("SELECT month, exits, voluntary_exits, other_exits, headcount_start FROM metrics.t07_exits_company_month "
               "WHERE month BETWEEN ? AND ? ORDER BY month", (start, end))
    r12 = query("SELECT exits_12m, attrition_rate_12m_pct FROM metrics.m05_attrition_rate_rolling_12m_company "
                "WHERE month = ?", (end,))
    rate12 = float(r12.attrition_rate_12m_pct.iloc[0]) if len(r12) else None
else:
    ex = query(f"""SELECT month, SUM(exits) AS exits, SUM(voluntary_exits) AS voluntary_exits,
                          SUM(other_exits) AS other_exits, SUM(headcount_start) AS headcount_start
                   FROM metrics.t07_exits_dept_month WHERE month BETWEEN ? AND ? AND department_id IN ({in_list})
                   GROUP BY 1 ORDER BY 1""", (start, end, *ids))
    a = query(f"""SELECT SUM(exits_12m) AS e, SUM(avg_headcount_12m) AS h FROM metrics.t07_attrition_12m_dept
                  WHERE month = ? AND department_id IN ({in_list})""", (end, *ids))
    rate12 = round(100 * a.e[0] / a.h[0], 2) if a.h[0] else None
exits, vol = int(ex.exits.sum()), int(ex.voluntary_exits.sum())

k1, k2, k3, k4 = st.columns(4)
k1.metric("Exits in period", f"{exits}")
k2.metric("Voluntary", f"{100 * vol / exits:.0f}%" if exits else "n/a", help="Resignations / all exits")
k3.metric("Attrition, last 12 months", f"{rate12:.1f}%" if rate12 is not None else "n/a",
          help="M05: leavers in the 12 months to the end month / average headcount over those months x 100")
k4.metric("Average monthly attrition", f"{100 * exits / ex.headcount_start.sum():.2f}%" if exits else "0%",
          help="M04 pooled over the period: exits / headcount at the start of each month")
st.caption(f"Showing {scope}, {fmt_month(start)} to {fmt_month(end)}. Department-months with fewer than 10 people "
           "at the start are hidden (M04 rule), so Executive Office and some Legal months appear only in company totals.")

# ------------------------------------------------------------------ 1. exits per month
peak = ex.loc[ex.exits.idxmax()]
st.subheader(f"{exits} people left, {vol} by choice; the busiest month was {fmt_month(peak.month)} "
             f"({int(peak.exits)} exits)")
fig = go.Figure([
    go.Bar(x=ex.month, y=ex.voluntary_exits, name="Voluntary (resigned)", marker_color=ORANGE,
           hovertemplate="%{x|%b %Y}: %{y} resigned<extra></extra>"),
    go.Bar(x=ex.month, y=ex.other_exits, name="Other (terminated, contract ended)", marker_color=GREY,
           hovertemplate="%{x|%b %Y}: %{y} other exits<extra></extra>"),
])
fig.update_layout(**{**LAYOUT, "barmode": "stack", "bargap": 0.3, "showlegend": True,
                     "legend": dict(orientation="h", y=1.1, x=0, traceorder="normal")})
st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
st.markdown(f"**Insight:** {vol} of {exits} exits ({100 * vol / max(exits, 1):.0f}%) were resignations, so most "
            "attrition is people choosing to go, which retention work can influence.")

left, right = st.columns(2)

# ------------------------------------------------------------------ 2. 12-month attrition by department
with left:
    d12 = query("""SELECT department_name, exits_12m, avg_headcount_12m, attrition_rate_12m_pct, voluntary_attrition_12m_pct
                   FROM metrics.t07_attrition_12m_dept WHERE month = ? ORDER BY attrition_rate_12m_pct""", (end,))
    comp = query("SELECT attrition_rate_12m_pct FROM metrics.m05_attrition_rate_rolling_12m_company WHERE month = ?", (end,))
    top = d12.iloc[-1]
    st.subheader(f"{top.department_name} loses people fastest: {top.attrition_rate_12m_pct:.1f}% in 12 months")
    hl = set(picked) if picked else {top.department_name}
    fig = go.Figure(go.Bar(
        x=d12.attrition_rate_12m_pct, y=d12.department_name, orientation="h",
        marker_color=[ORANGE if n in hl else GREY for n in d12.department_name],
        text=[f"{v:.1f}%" for v in d12.attrition_rate_12m_pct], textposition="outside", cliponaxis=False,
        customdata=d12[["exits_12m", "avg_headcount_12m"]],
        hovertemplate="%{y}: %{x:.1f}%<br>%{customdata[0]:.0f} leavers / %{customdata[1]:.1f} average headcount<extra></extra>"))
    if len(comp):
        fig.add_vline(x=float(comp.iloc[0, 0]), line=dict(color=BLUE, width=1, dash="dot"),
                      annotation_text=f"company {float(comp.iloc[0, 0]):.1f}%", annotation_font_color=BLUE,
                      annotation_position="bottom right")
    fig.update_layout(**{**LAYOUT, "height": max(260, 32 * len(d12))})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown(f"**Insight:** {int(top.exits_12m)} leavers out of about {top.avg_headcount_12m:.0f} people in the 12 months "
                f"to {fmt_month(end)}. Small departments swing a lot: one exit in a team of 16 is 6 points.")

# ------------------------------------------------------------------ 3. tenure at exit (company)
with right:
    ORDER = ["1. Under 6 months", "2. 6-12 months", "3. 1-2 years", "4. 2-5 years", "5. 5 years +"]
    tb = query("""SELECT tenure_band, SUM(exits) AS exits FROM metrics.t07_exits_by_tenure_company
                  WHERE month BETWEEN ? AND ? GROUP BY 1""", (start, end)).set_index("tenure_band").reindex(ORDER).fillna(0)
    early = int(tb.loc[ORDER[:3]].exits.sum())
    allx = int(tb.exits.sum())
    st.subheader(f"{early} of {allx} leavers ({100 * early / max(allx, 1):.0f}%) had been here under 2 years")
    fig = go.Figure(go.Bar(x=[b[3:] for b in ORDER], y=tb.exits,
                           marker_color=[ORANGE if i < 3 else GREY for i in range(5)],
                           text=tb.exits.astype(int), textposition="outside", cliponaxis=False,
                           hovertemplate="%{x}: %{y} leavers<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "bargap": 0.35})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown("**Insight:** tenure at exit = exit date − hire date. Whole company (a department view of single "
                "leavers would point at people); the department table below uses 12-month windows instead.")

# ------------------------------------------------------------------ 4. tenure by department (12-month window)
st.subheader(f"Tenure at exit by department, 12 months to {fmt_month(end)}")
td = query("""SELECT department_name AS "Department", leavers_12m AS "Leavers", voluntary AS "Voluntary",
                     left_within_1y AS "Left within 1 year", left_within_2y AS "Left within 2 years",
                     median_tenure_months AS "Median tenure (months)"
              FROM metrics.t07_tenure_at_exit_dept_12m WHERE month = ? ORDER BY 2 DESC""", (end,))
tot12 = query("""SELECT SUM(exits) FROM metrics.t07_exits_by_tenure_company WHERE month > ? AND month <= ?""",
              (pd.Timestamp(end) - pd.DateOffset(months=12), end)).iloc[0, 0] or 0
rest = int(tot12) - int(td["Leavers"].sum())
st.dataframe(td, hide_index=True, use_container_width=True)
st.caption(f"Only departments with at least 5 leavers in the window are listed. The other {rest} leavers are in "
           "departments with fewer than 5 and are counted in the company chart above only.")

# ================================================================== PREDICTED
st.divider()
with st.container(border=True):
    st.header("🔮 Predicted, not certain")
    rc = query("SELECT * FROM metrics.t07_risk_company ORDER BY as_of_date DESC LIMIT 1").iloc[0]
    st.info(f"**This is a model's estimate, not a fact.** Scores from `{rc.model_version}` as of "
            f"{rc.as_of_date:%d %b %Y}: {rc.model_note} Shown only for groups of at least 10 people; no names, "
            f"no individual scores. {int(rc.stale_rows_excluded)} out-of-date scores were left out (DQ-C11).")
    p1, p2, p3 = st.columns(3)
    p1.metric("People scored", f"{int(rc.employees_scored)}")
    p2.metric("In the High band", f"{int(rc.high)} ({100 * rc.high / rc.employees_scored:.1f}%)",
              help="M27 high-risk share. High = top 10% of scores")
    last12 = query("SELECT exits_12m FROM metrics.m05_attrition_rate_rolling_12m_company ORDER BY month DESC LIMIT 1")
    p3.metric("Expected leavers, next 12 months", f"≈ {rc.expected_leavers_12m:.0f}",
              help="Sum of every person's predicted probability. Compare: "
                   f"{int(last12.iloc[0, 0])} people actually left in the last 12 months.")

    gtype = st.radio("Group by", ["Department", "Job level", "Tenure", "Work mode"], horizontal=True)
    rg = query("""SELECT group_value, employees_scored, high, medium, high_risk_share_pct, high_or_medium_share_pct
                  FROM metrics.t07_risk_by_group WHERE group_type = ? AND as_of_date = ?
                  ORDER BY high_or_medium_share_pct""", (gtype, rc.as_of_date))
    if gtype in ("Tenure", "Job level"):
        rg = rg.sort_values("group_value", ascending=False)
    shown = int(rg.employees_scored.sum())
    worst = rg.loc[rg.high_risk_share_pct.idxmax()]
    st.subheader(f"Predicted: {worst.group_value} has the largest High-risk share "
                 f"({worst.high_risk_share_pct:.0f}% vs {100 * rc.high / rc.employees_scored:.0f}% overall)")
    fig = go.Figure([
        go.Bar(y=rg.group_value, x=rg.high_risk_share_pct, name="High", orientation="h", marker_color=ORANGE,
               customdata=rg[["high", "employees_scored"]],
               hovertemplate="%{y}: %{x:.0f}% High (%{customdata[0]} of %{customdata[1]})<extra></extra>"),
        go.Bar(y=rg.group_value, x=rg.high_or_medium_share_pct - rg.high_risk_share_pct, name="Medium",
               orientation="h", marker_color="#f4b49a", customdata=rg[["medium", "employees_scored"]],
               hovertemplate="%{y}: %{x:.0f}% Medium (%{customdata[0]} of %{customdata[1]})<extra></extra>"),
    ])
    fig.update_layout(**{**LAYOUT, "barmode": "stack", "showlegend": True, "height": max(240, 34 * len(rg) + 40),
                         "legend": dict(orientation="h", y=1.12, x=0, traceorder="normal"),
                         "xaxis": dict(showgrid=False, title="share of people (%)", ticksuffix="%")})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    hidden = int(rc.employees_scored) - shown
    st.caption(f"{shown} of {int(rc.employees_scored)} scored people are in groups shown here"
               + (f"; {hidden} are in groups under 10 people and are hidden." if hidden else "."))

    th = query("""SELECT theme, mentions_high, mentions_medium, mentions FROM metrics.t07_risk_reason_themes
                  WHERE as_of_date = ? ORDER BY mentions""", (rc.as_of_date,))
    st.subheader(f"Predicted: the model points most often to '{th.iloc[-1].theme.lower()}'")
    fig = go.Figure([
        go.Bar(y=th.theme, x=th.mentions_high, name="High band", orientation="h", marker_color=ORANGE,
               hovertemplate="%{y}: %{x} mentions (High)<extra></extra>"),
        go.Bar(y=th.theme, x=th.mentions_medium, name="Medium band", orientation="h", marker_color="#f4b49a",
               hovertemplate="%{y}: %{x} mentions (Medium)<extra></extra>"),
    ])
    fig.update_layout(**{**LAYOUT, "barmode": "stack", "showlegend": True, "height": 260,
                         "legend": dict(orientation="h", y=1.15, x=0, traceorder="normal")})
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.caption("Each High or Medium person has up to 3 reasons from the model; reasons are grouped into 5 themes "
               "and counted. A reason is what moved the score, not a proven cause.")

    st.markdown("""
**What the prediction is**
* A score between 0 and 1 from a simple baseline model (logistic regression) trained on past leavers: roughly
  "how likely is someone like this to leave in the next 12 months".
* Bands are relative: *High* = the top 10% of scores, *Medium* = the next 20%. So 10% of people are always High.
* A prompt for a conversation: which groups might need a stay interview, a pay review or a manager check-in.

**What it is not**
* Not a decision about any person, and not a reason to change anyone's pay, rating or role.
* Not a certainty: most High-band people will stay, and some Low-band people will leave.
* Not validated yet: the scores are from one date, so we cannot yet compare them with who actually left.
""")

# ================================================================== FINDINGS
st.divider()
st.subheader("The 3 biggest findings")
c12 = query("SELECT * FROM metrics.m05_attrition_rate_rolling_12m_company WHERE month IN (?, ?) ORDER BY month",
            (months[-13], months[-1]))
ops = query("""SELECT * FROM metrics.t07_attrition_12m_dept WHERE month IN (?, ?) ORDER BY month""",
            (months[-13], months[-1]))
cs = query("""SELECT * FROM metrics.t07_risk_by_group WHERE group_type = 'Department'
              AND group_value = 'Customer Support'""").iloc[0]
cs_act = ops[(ops.department_name == "Customer Support")].set_index("month").attrition_rate_12m_pct
on = query("SELECT * FROM metrics.t07_risk_by_group WHERE group_type = 'Work mode' ORDER BY high_risk_share_pct DESC")
tb12 = query("""SELECT tenure_band, SUM(exits) AS exits FROM metrics.t07_exits_by_tenure_company
                WHERE month > ? AND month <= ? GROUP BY 1""", (months[-13], months[-1])).set_index("tenure_band").exits
last = ops[ops.month == pd.Timestamp(months[-1])].sort_values("attrition_rate_12m_pct", ascending=False)
prev = ops[ops.month == pd.Timestamp(months[-13])].set_index("department_name").attrition_rate_12m_pct
t1, t2 = last.iloc[0], last.iloc[1]
st.markdown(f"""
1. **Attrition is easing overall but jumped in two departments.** Company 12-month attrition fell from
   **{c12.attrition_rate_12m_pct.iloc[0]:.1f}%** ({fmt_month(c12.month.iloc[0])}) to **{c12.attrition_rate_12m_pct.iloc[1]:.1f}%**
   ({fmt_month(c12.month.iloc[1])}). But **{t1.department_name}** is at **{t1.attrition_rate_12m_pct:.1f}%**
   (was {prev.get(t1.department_name, 0):.1f}%) and **{t2.department_name}** at **{t2.attrition_rate_12m_pct:.1f}%**
   (was {prev.get(t2.department_name, 0):.1f}%); {int(t1.voluntary_exits_12m + t2.voluntary_exits_12m)} of their
   {int(t1.exits_12m + t2.exits_12m)} leavers resigned.
2. **People leave early.** {int(tb12.loc[ORDER[:3]].sum())} of {int(tb12.sum())} leavers in the last 12 months
   ({100 * tb12.loc[ORDER[:3]].sum() / tb12.sum():.0f}%) had been here less than 2 years and
   {int(tb12.loc[ORDER[:2]].sum())} less than 1 year: onboarding and the first two years are where retention pays off.
3. **Predicted risk is concentrated where exits are still low (prediction).** Customer Support has
   **{int(cs.high)} of {int(cs.employees_scored)}** people in the High band (**{cs.high_risk_share_pct:.0f}%**, the company
   average is {100 * rc.high / rc.employees_scored:.0f}%), yet its actual 12-month attrition fell from
   {cs_act.iloc[0]:.1f}% to **{cs_act.iloc[-1]:.1f}%**. Onsite staff score High {on.iloc[0].high_risk_share_pct:.0f}% of the
   time against {on.iloc[-1].high_risk_share_pct:.0f}% for {on.iloc[-1].group_value.lower()}. Worth a conversation with
   Support leads about workload and onsite rotas before it turns into exits; it is a signal, not a forecast of names.
""")

with st.expander("Rules and where these numbers come from"):
    st.markdown("""
* **Exits, voluntary exits, attrition %** come from `fact_headcount_monthly`, exactly like M03 / M04 / M05 / M06.
* **Voluntary** = resigned. *Other* = terminated or fixed-term contract ended.
* **Tenure at exit** = months from hire date to exit date, from the person's last record in `dim_employee`.
* **Predicted risk** = `fact_attrition_risk` latest batch; 5 stale scores excluded (DQ-C11). Department via `employee_key`.
* **Privacy:** department-months under 10 people, tenure groups under 5 leavers and risk groups under 10 people are hidden.

| Chart | Metric view |
|---|---|
| Cards, exits per month | `metrics.t07_exits_company_month` / `metrics.t07_exits_dept_month` |
| 12-month attrition | `metrics.m05_attrition_rate_rolling_12m(_company)`, `metrics.t07_attrition_12m_dept` |
| Tenure at exit | `metrics.t07_exits_by_tenure_company`, `metrics.t07_tenure_at_exit_dept_12m` |
| Predicted risk | `metrics.t07_risk_company`, `metrics.t07_risk_by_group`, `metrics.t07_risk_reason_themes` |
""")
