"""Task 8 (PQ-08) - Team productivity: velocity, cycle time, on-time delivery and blocked work.

16 teams x 38 two-week sprints (Apr 2025 - Sep 2026). The rules are printed at the top of the page because a
team number means nothing until everyone agrees how it was counted.
Reads ONLY metric views (dashboard/db.py refuses anything else).
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.db import query
from dashboard.style import BLUE, GREY, LAYOUT, ORANGE, PLOTLY_CONFIG

st.title("Team productivity")

st.info("""**How we count (rules)**
* **Planned** = all tasks in the sprint except *Cancelled*. Cancelled work is a decision to stop, not a failure to deliver,
so it is left out of planned, done and velocity, and shown on its own.
* **Velocity** = story points of Done tasks (M24). Teams estimate points differently, so compare a team with *itself*;
across teams look at completion, on-time and blocked work, with team size beside them.
* **Completion** = Done / Planned (M22) · **On-time** = Done by sprint end / Done (M23) · **Cycle time** = days from start to
completion, Done tasks only (M25)
* **Blocked / Reopened** = share of planned tasks Blocked at the cut-off / reopened at least once.
* 20 tasks with impossible dates were quarantined in Task 1 and are not counted.""")

# ------------------------------------------------------------------ filters
ts = query("SELECT * FROM metrics.t08_team_sprint ORDER BY sprint_no, team_id")
sprints = ts[["sprint_no", "sprint_id", "sprint_start_date", "sprint_end_date"]].drop_duplicates().sort_values("sprint_no")
label = {r.sprint_id: f"{r.sprint_id} · {r.sprint_start_date:%d %b} – {r.sprint_end_date:%d %b %Y}"
         for r in sprints.itertuples()}
teams = ts[["team_id", "team_name", "department_name", "active_members"]].drop_duplicates().sort_values("team_id")
f1, f2 = st.columns([2, 3])
picked = f1.multiselect("Team", teams.team_name.tolist(), placeholder="All 16 teams")
sprint = f2.select_slider("Sprint", options=sprints.sprint_id.tolist(), value=sprints.sprint_id.iloc[-1],
                          format_func=lambda s: label[s])
sel = ts[ts.team_name.isin(picked)] if picked else ts
scope = "all 16 teams" if not picked else ", ".join(picked)
cur = sel[sel.sprint_id == sprint]


def rates(df):
    s = df[["planned_tasks", "done_tasks", "on_time_tasks", "velocity_points", "cycle_days_total", "blocked_tasks",
            "reopened_tasks", "cancelled_tasks"]].sum()
    return s, dict(completion=100 * s.done_tasks / s.planned_tasks, on_time=100 * s.on_time_tasks / s.done_tasks,
                   cycle=s.cycle_days_total / s.done_tasks, blocked=100 * s.blocked_tasks / s.planned_tasks,
                   reopened=100 * s.reopened_tasks / s.planned_tasks)


s_now, r_now = rates(cur)
s_all, r_all = rates(sel)
k = st.columns(6)
k[0].metric("Completion", f"{r_now['completion']:.1f}%", f"{r_now['completion'] - r_all['completion']:+.1f} vs all sprints")
k[1].metric("On-time", f"{r_now['on_time']:.1f}%", f"{r_now['on_time'] - r_all['on_time']:+.1f} vs all sprints")
k[2].metric("Velocity", f"{int(s_now.velocity_points):,} pts",
            f"{s_now.velocity_points - s_all.velocity_points / 38:+,.0f} vs avg")
k[3].metric("Cycle time", f"{r_now['cycle']:.2f} days", f"{r_now['cycle'] - r_all['cycle']:+.2f} vs all sprints",
            delta_color="inverse")
k[4].metric("Blocked", f"{r_now['blocked']:.1f}%", f"{r_now['blocked'] - r_all['blocked']:+.1f} vs all sprints",
            delta_color="inverse")
k[5].metric("Cancelled", f"{int(s_now.cancelled_tasks)} tasks", help="Not counted as planned or done (see rules)")
st.caption(f"{label[sprint]} for {scope}. Deltas compare this sprint with the average of all 38 sprints.")

# ------------------------------------------------------------------ 1. team table for the sprint
st.subheader(f"Team by team in {sprint}")
tt = cur.assign(**{"Team": cur.team_name, "People": cur.active_members}).set_index("Team")[
    ["People", "planned_tasks", "done_tasks", "completion_rate_pct", "on_time_rate_pct", "velocity_points",
     "velocity_per_member", "avg_cycle_time_days", "blocked_tasks", "reopened_tasks", "cancelled_tasks"]].rename(columns={
        "planned_tasks": "Planned", "done_tasks": "Done", "completion_rate_pct": "Completion %",
        "on_time_rate_pct": "On-time %", "velocity_points": "Velocity (pts)", "velocity_per_member": "Pts per person",
        "avg_cycle_time_days": "Cycle (days)", "blocked_tasks": "Blocked", "reopened_tasks": "Reopened",
        "cancelled_tasks": "Cancelled"}).sort_values("Completion %")
st.dataframe(tt.style.format({"Velocity (pts)": "{:,.0f}", "Completion %": "{:.1f}", "On-time %": "{:.1f}", "Pts per person": "{:.2f}",
                              "Cycle (days)": "{:.2f}"})
             .background_gradient(subset=["Blocked"], cmap="Oranges"),
             use_container_width=True, height=36 * (len(tt) + 1) + 3)
st.caption("Sorted by completion, lowest first. *Pts per person* is context for team size, not a ranking: "
           "a point is not the same size in every team.")

left, right = st.columns(2)

# ------------------------------------------------------------------ 2. completion and velocity trend
by_sprint = sel.groupby(["sprint_no", "sprint_id"]).agg(
    planned=("planned_tasks", "sum"), done=("done_tasks", "sum"), points=("velocity_points", "sum"),
    blocked=("blocked_tasks", "sum")).reset_index()
by_sprint["completion"] = 100 * by_sprint.done / by_sprint.planned
by_sprint["blocked_pct"] = 100 * by_sprint.blocked / by_sprint.planned
with left:
    lo = by_sprint.loc[by_sprint.completion.idxmin()]
    st.subheader(f"Completion was lowest in {lo.sprint_id} ({lo.completion:.1f}%)")
    fig = go.Figure(go.Scatter(
        x=by_sprint.sprint_no, y=by_sprint.completion, mode="lines+markers", line=dict(color=BLUE, width=2),
        marker=dict(size=7, color=[ORANGE if s == sprint else BLUE for s in by_sprint.sprint_id]),
        customdata=by_sprint.sprint_id, hovertemplate="%{customdata}: %{y:.1f}% done<extra></extra>"))
    fig.update_layout(**LAYOUT, xaxis_title="sprint", yaxis_ticksuffix="%")
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown(f"**Insight:** {scope[0].upper() + scope[1:]} finished {by_sprint.completion.min():.1f}% to "
                f"{by_sprint.completion.max():.1f}% of planned work per sprint. The selected sprint is orange.")
with right:
    hi = by_sprint.loc[by_sprint.points.idxmax()]
    st.subheader(f"Velocity peaked in {hi.sprint_id} ({int(hi.points):,} points)")
    fig = go.Figure(go.Bar(x=by_sprint.sprint_no, y=by_sprint.points,
                           marker_color=[ORANGE if s == sprint else BLUE for s in by_sprint.sprint_id],
                           customdata=by_sprint.sprint_id, hovertemplate="%{customdata}: %{y:,} points<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "bargap": 0.25}, xaxis_title="sprint")
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown(f"**Insight:** average {by_sprint.points.mean():,.0f} points a sprint. Velocity is the sum of the "
                "selected teams; compare it with the same teams' earlier sprints, not with another team.")

left, right = st.columns(2)

# ------------------------------------------------------------------ 3. blocked work over time
with left:
    bw = by_sprint.loc[by_sprint.blocked_pct.idxmax()]
    st.subheader(f"Blocked work spiked in {bw.sprint_id}: {int(bw.blocked)} tasks ({bw.blocked_pct:.1f}%)")
    fig = go.Figure(go.Bar(x=by_sprint.sprint_no, y=by_sprint.blocked_pct,
                           marker_color=[ORANGE if v == bw.blocked_pct else GREY for v in by_sprint.blocked_pct],
                           customdata=by_sprint[["sprint_id", "blocked"]],
                           hovertemplate="%{customdata[0]}: %{customdata[1]} blocked (%{y:.1f}%)<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "bargap": 0.25}, xaxis_title="sprint", yaxis_ticksuffix="%")
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    st.markdown("**Insight:** blocked = still Blocked at the 30 Sep 2026 cut-off. Old sprints with blocked tasks are "
                "work nobody unblocked: a backlog to clear, not just a past delay.")

# ------------------------------------------------------------------ 4. blocked and reopened by team (all sprints)
with right:
    team_all = ts.groupby("team_name").agg(planned=("planned_tasks", "sum"), blocked=("blocked_tasks", "sum"),
                                           reopened=("reopened_tasks", "sum")).reset_index()
    team_all["blocked_pct"] = 100 * team_all.blocked / team_all.planned
    team_all["reopened_pct"] = 100 * team_all.reopened / team_all.planned
    team_all = team_all.sort_values("blocked_pct")
    top = team_all.iloc[-1]
    st.subheader(f"{top.team_name} has the most blocked work: {top.blocked_pct:.1f}% of planned tasks")
    hl = set(picked) if picked else {top.team_name}
    fig = go.Figure([
        go.Bar(y=team_all.team_name, x=team_all.blocked_pct, orientation="h", name="Blocked",
               marker_color=[ORANGE if n in hl else GREY for n in team_all.team_name],
               customdata=team_all[["blocked", "reopened_pct"]],
               hovertemplate="%{y}: %{x:.1f}% blocked (%{customdata[0]} tasks)<br>%{customdata[1]:.1f}% reopened<extra></extra>"),
    ])
    fig.update_layout(**{**LAYOUT, "height": 34 * len(team_all) + 40}, xaxis_ticksuffix="%")
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
    rq = team_all.loc[team_all.reopened_pct.idxmax()]
    st.markdown(f"**Insight:** all 38 sprints. Reopened work is highest in **{rq.team_name}** "
                f"({rq.reopened_pct:.1f}% of planned tasks); hover a bar for each team's reopen rate.")

# ------------------------------------------------------------------ findings and verification
st.divider()
st.subheader("Three findings about team health")
tall = ts.groupby(["team_name", "active_members"]).agg(
    planned=("planned_tasks", "sum"), done=("done_tasks", "sum"), on_time=("on_time_tasks", "sum"),
    points=("velocity_points", "sum"), cycle=("cycle_days_total", "sum"), blocked=("blocked_tasks", "sum"),
    reopened=("reopened_tasks", "sum")).reset_index()
tall["completion"] = 100 * tall.done / tall.planned
tall["on_time_pct"] = 100 * tall.on_time / tall.done
tall["cycle_days"] = tall.cycle / tall.done
tall["blocked_pct"] = 100 * tall.blocked / tall.planned
tall["reopened_pct"] = 100 * tall.reopened / tall.planned
tall["pts_per_person"] = tall.points / 38 / tall.active_members
best, worst = tall.loc[tall.completion.idxmax()], tall.loc[tall.completion.idxmin()]
low3 = tall.nsmallest(3, "completion")
spike = ts.groupby("sprint_id").agg(b=("blocked_tasks", "sum"), p=("planned_tasks", "sum"))
spike["pct"] = 100 * spike.b / spike.p
sp = spike.pct.idxmax()
fast = tall.loc[tall.pts_per_person.idxmax()]
st.markdown(f"""
1. **Delivery differences are about finishing, not speed.** Cycle time is {tall.cycle_days.min():.1f}–{tall.cycle_days.max():.1f}
   days and on-time {tall.on_time_pct.min():.0f}–{tall.on_time_pct.max():.0f}% in every team, but completion ranges from
   **{worst.completion:.1f}%** ({worst.team_name}) to **{best.completion:.1f}%** ({best.team_name}). The three lowest
   ({', '.join(low3.team_name)}) are also among the most blocked: work stalls, it does not run slowly.
2. **{worst.team_name} needs help unblocking.** {int(worst.blocked)} tasks ({worst.blocked_pct:.1f}% of planned) are still
   Blocked, against {best.blocked_pct:.1f}% in {best.team_name}. Blocked work across all teams spiked in **{sp}**
   ({int(spike.loc[sp].b)} tasks, {spike.loc[sp].pct:.1f}%), the sprint ending 6 Mar 2026.
3. **The highest output per person is not the cleanest.** {fast.team_name} delivers the most points per person
   (**{fast.pts_per_person:.2f}** a sprint) but reopens **{fast.reopened_pct:.1f}%** of its tasks against
   {tall.reopened_pct.median():.1f}% for the median team. Speed with rework is borrowed time; worth a look at its
   definition of done.
""")

with st.expander("Verification: two teams checked by hand from the raw CSV (python -m tests.hand_checks_teams)"):
    st.markdown("""
| Team, period | Ingredients (from `fact_task.csv`) | Completion | On-time | Velocity | Cycle time |
|---|---|---|---|---|---|
| T04 QA Automation, SP-38 | 66 tasks − 1 cancelled = 65 planned; 59 done; 56 on time; 227 pts; 266 cycle days | 59 ÷ 65 = **90.77%** ✅ | 56 ÷ 59 = **94.92%** ✅ | **227** ✅ | 266 ÷ 59 = **4.51** ✅ |
| T04 QA Automation, all 38 sprints | 1,951 − 63 = 1,888 planned; 1,821 done; 1,712 on time; 6,339 pts; 8,579 days | **96.45%** ✅ | **94.01%** ✅ | 6,339 ÷ 38 = **166.8** ✅ | **4.71** ✅ |
| T15 Internal IT, SP-38 | 44 tasks, 0 cancelled; 37 done; 36 on time; 161 pts; 178 days | 37 ÷ 44 = **84.09%** ✅ | 36 ÷ 37 = **97.30%** ✅ | **161** ✅ | 178 ÷ 37 = **4.81** ✅ |
| T15 Internal IT, all 38 sprints | 2,044 − 61 = 1,983 planned; 1,590 done; 1,471 on time; 5,458 pts; 7,642 days | **80.18%** ✅ | **92.52%** ✅ | 5,458 ÷ 38 = **143.6** ✅ | **4.81** ✅ |

All 24 numbers (including blocked % and reopened %) equal `metrics.t08_team_sprint`. Source: `metrics.t08_team_sprint`
(= M22, M23, M24, M25 for every team-sprint, tested in `tests/test_phase2.py`).
""")
