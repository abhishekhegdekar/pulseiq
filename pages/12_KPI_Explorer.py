"""Task 18 (PQ-18) - Self-service KPI explorer with privacy.

Pick a metric and a level, then drill: company -> department -> team. Reads metrics.t18_explorer, where values that
must not be seen are already NULL (sql/t18_explorer.sql). The role rules (dashboard/roles.py) are applied to the data
before anything is drawn, so a hidden or out-of-scope number never reaches the browser.
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import auth, roles
from dashboard.db import query
from dashboard.style import BLUE, LAYOUT, PLOTLY_CONFIG, fmt_inr, fmt_month

MAX_ATTEMPTS = 5

st.title("KPI explorer")
st.caption("Choose a metric and a level, then drill from the whole company to a department to a team. Groups too small "
           "to show safely are hidden in the data itself, and what you can open depends on your role.")

users = roles.load_users()
access = query("SELECT * FROM metrics.t18_role_access")
catalog = query("SELECT * FROM metrics.t18_explorer_metrics ORDER BY sort_order")
hashes = auth.configured_hashes(st.secrets)


def current_user() -> roles.User:
    name = st.session_state.get("pq_user")
    return users.get(name, roles.GUEST) if name else roles.GUEST


# ------------------------------------------------------------------ sign-in
user = current_user()
with st.container(border=True):
    left, right = st.columns([3, 2])
    who = "Guest (not signed in)" if user.role == "GUEST" else f"{user.username} · {user.role}"
    left.markdown(f"**Viewing as:** {who}  \n{user.sees}")
    if user.role != "GUEST":
        if right.button("Sign out"):
            st.session_state.pop("pq_user", None)
            st.rerun()
    elif not hashes:
        right.info("Sign-in is not set up on this copy, so everyone gets the guest view (company level).")
    elif st.session_state.get("pq_attempts", 0) >= MAX_ATTEMPTS:
        right.error("Too many wrong passwords. Reload the page to try again.")
    else:
        with right.popover("Sign in as a demo user"):
            with st.form("signin", clear_on_submit=True):
                name = st.selectbox("User", sorted(users), format_func=lambda u: f"{u} ({users[u].role})")
                pw = st.text_input("Password", type="password")
                if st.form_submit_button("Sign in"):
                    if name in hashes and auth.verify(pw, hashes[name]):
                        st.session_state["pq_user"] = name
                        st.session_state["pq_attempts"] = 0
                        st.rerun()
                    st.session_state["pq_attempts"] = st.session_state.get("pq_attempts", 0) + 1
                    st.error("Wrong user or password.")

# ------------------------------------------------------------------ choices (a bookmark in the address bar can preset them)
# The view asked for in the link is remembered for the session, so it survives signing in.
qp = st.session_state.setdefault("pq_requested", {k: st.query_params[k] for k in st.query_params})
allowed = roles.allowed_metrics(user, catalog, access)
ids = list(allowed.metric_id)
metric_id = st.selectbox("Metric", ids, index=ids.index(qp["metric"]) if qp.get("metric") in ids else 0,
                         format_func=lambda m: f"{allowed.set_index('metric_id').at[m, 'label']} ({m})")
meta = allowed.set_index("metric_id").loc[metric_id]
levels = roles.allowed_levels(user, meta.family, access)

data = query("SELECT * FROM metrics.t18_explorer WHERE metric_id = ? ORDER BY month, level_order, department_name, team_name",
             (metric_id,))
data = roles.visible_rows(data, user, meta.family, access)          # role rules BEFORE anything is shown
data["month"] = pd.to_datetime(data["month"]).dt.date

c1, c2 = st.columns([2, 1])
level = c1.radio("Level", levels, horizontal=True,
                 index=levels.index(qp["level"]) if qp.get("level") in levels else 0,
                 help="Company, then department, then team. Your role decides which levels you can open.")
months = sorted(data.month.unique())
want = pd.to_datetime(qp.get("month")).date() if qp.get("month") else None
month = c2.selectbox("Month", months[::-1], index=months[::-1].index(want) if want in months else 0, format_func=fmt_month)


def show(v) -> str:
    if v is None or pd.isna(v):
        return "–"
    if meta.unit == "inr":
        return fmt_inr(v)
    if meta.unit == "pct":
        return f"{v:.2f}%"
    return f"{int(v):,}"


def bars(frame: pd.DataFrame, label_col: str, title: str):
    shown = frame[frame.value.notna()].sort_values("value")
    if shown.empty:
        st.info("Nothing at this level can be shown for this month: every group is too small or protects one that is.")
        return
    fig = go.Figure(go.Bar(x=shown.value, y=shown[label_col], orientation="h", marker_color=BLUE,
                           text=[show(v) for v in shown.value], textposition="outside", cliponaxis=False,
                           customdata=shown.group_size,
                           hovertemplate="%{y}: %{text}<br>group size %{customdata}<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "height": 60 + 34 * len(shown)})
    fig.update_xaxes(showticklabels=False)
    st.markdown(f"**{title}**")
    st.plotly_chart(fig, config=PLOTLY_CONFIG, width="stretch")


def hidden_note(frame: pd.DataFrame, label_col: str):
    hid = frame[frame.status.str.startswith("Hidden")]
    if len(hid):
        items = "; ".join(f"{r[label_col]} ({r.status.removeprefix('Hidden: ')})" for _, r in hid.iterrows())
        st.info(f"🔒 {len(hid)} group(s) hidden to protect privacy: {items}. Hidden groups are still counted in the "
                "totals above them.")


def table(frame: pd.DataFrame, label_col: str, label: str):
    t = frame[[label_col, "value", "group_size", "status"]].copy()
    t["value"] = [show(v) for v in t.value]
    t["group_size"] = ["–" if pd.isna(g) else f"{int(g):,}" for g in t.group_size]
    t = t.rename(columns={label_col: label, "value": meta.label, "group_size": f"Group size ({meta.group_unit})",
                          "status": "Status"})
    st.dataframe(t, hide_index=True, width="stretch")


def trend(frame: pd.DataFrame, name: str):
    f = frame.sort_values("month")
    st.markdown(f"**{meta.label}: {name}, month by month**")
    if f.value.notna().sum() == 0:
        st.info(f"No trend to draw for {name}: it is hidden in every month (too small, or it protects a smaller "
                "group). Its numbers still count in the totals above it.")
        return
    fig = go.Figure(go.Scatter(x=[fmt_month(m) for m in f.month], y=f.value, mode="lines+markers",
                               line=dict(color=BLUE, width=2), connectgaps=False,
                               hovertemplate="%{x}: %{y}<extra></extra>"))
    fig.update_layout(**{**LAYOUT, "height": 260})
    st.plotly_chart(fig, config=PLOTLY_CONFIG, width="stretch")
    gaps = int(f.value.isna().sum())
    if gaps:
        st.caption(f"{gaps} month(s) left blank: the group was too small, or protected a smaller one, in those months.")


now = data[data.month == month]
dept_pick = team_pick = None

# ------------------------------------------------------------------ company -> department -> team
if level == "Company":
    co = now[now.level == "Company"]
    st.metric(f"{meta.label}, whole company, {fmt_month(month)}", show(co.value.iloc[0]) if len(co) else "–")
    trend(data[data.level == "Company"], "whole company")

elif level == "Department":
    d = now[now.level == "Department"]
    bars(d, "department_name", f"{meta.label} by department, {fmt_month(month)}")
    hidden_note(d, "department_name")
    table(d, "department_name", "Department")
    teams_ok = "Team" in levels
    options = [r.department_id for r in d.itertuples() if pd.notna(r.value)]
    if teams_ok:
        team_depts = set(data[data.level == "Team"].department_id)
        options = [o for o in options if o in team_depts]
    names = dict(zip(d.department_id, d.department_name))
    pre = qp.get("dept") if qp.get("dept") in options else None
    dept_pick = st.selectbox("Drill into a department" + ("" if teams_ok else " (trend only: your role cannot open teams)"),
                             [None] + options, index=([None] + options).index(pre),
                             format_func=lambda x: "Choose a department" if x is None else names[x])
    if dept_pick:
        if teams_ok:
            t = now[(now.level == "Team") & (now.department_id == dept_pick)]
            st.subheader(f"{names[dept_pick]}: teams")
            bars(t, "team_name", f"{meta.label} by team, {fmt_month(month)}")
            hidden_note(t, "team_name")
            table(t, "team_name", "Team")
        trend(data[(data.level == "Department") & (data.department_id == dept_pick)], names[dept_pick])

else:  # Team
    t_all = now[now.level == "Team"]
    depts = t_all.drop_duplicates("department_id")[["department_id", "department_name"]]
    if depts.empty:
        st.info("No team-level data for your role this month.")
    else:
        names = dict(zip(depts.department_id, depts.department_name))
        opts = list(depts.department_id)
        # open on the first department with at least one team shown this month (unless the link asks for another)
        shown_depts = list(t_all[t_all.value.notna()].department_id)
        first = next((i for i, o in enumerate(opts) if o in shown_depts), 0)
        dept_pick = st.selectbox("Department", opts, index=opts.index(qp["dept"]) if qp.get("dept") in opts else first,
                                 format_func=lambda x: names[x])
        t = t_all[t_all.department_id == dept_pick]
        bars(t, "team_name", f"{meta.label} by team in {names[dept_pick]}, {fmt_month(month)}")
        hidden_note(t, "team_name")
        table(t, "team_name", "Team")
        tnames = dict(zip(t.team_key, t.team_name))
        tops = [k for k in t.team_key]
        # default trend: the first team with at least one month shown
        hist = data[(data.level == "Team") & data.value.notna()]
        first_t = next((i for i, k in enumerate(tops) if k in set(hist.team_key)), 0)
        team_pick = st.selectbox("Team trend", tops, index=tops.index(qp["team"]) if qp.get("team") in tops else first_t,
                                 format_func=lambda x: tnames[x])
        trend(data[(data.level == "Team") & (data.team_key == team_pick)], tnames[team_pick])

# ------------------------------------------------------------------ bookmark (level-up): the view, never the role
st.query_params.from_dict({k: v for k, v in {"metric": metric_id, "level": level, "month": str(month),
                                              "dept": dept_pick, "team": team_pick}.items() if v})
st.caption("🔖 The address bar now holds this view: copy it to come back or share it. It never carries your role: "
           "someone who opens it sees only what their own role allows.")

with st.expander(f"What {meta.label} means and where it comes from"):
    st.markdown(f"""
**Definition ({metric_id}):** {meta.definition}
**Formula:** {meta.formula}
**Minimum group size:** {int(meta.min_group_size)} ({meta.group_unit}), from metric_dictionary
**Same number as:** `{meta.matches_view}` for the company and every department (checked by `tests/test_privacy.py`)
**Built in:** `sql/t18_explorer.sql` → `metrics.t18_explorer`
""")

with st.expander("How privacy is protected here"):
    st.markdown("""
1. **Small groups:** a group under the metric's minimum size (5 people, 10 for attrition, 5 tasks) is hidden.
2. **No subtraction:** if only one group under a total were hidden, it could be worked out as *total minus the others*.
   So a second group is hidden too (complementary suppression). Executive Office has 1 person; Legal & Compliance is
   hidden with it, so neither can be worked out.
3. **Teams of a hidden department are hidden.**
4. Hidden values are **not in the data at all**, not just greyed out, and the role rules are applied before drawing.

| Role | Can open |
|---|---|
| Guest / Executive | Company level for every metric |
| Manager | Own team only, people and delivery metrics (no pay) |
| HR | Every level for people metrics; pay by company and department, by team only in own department |
| Admin | Every level and every metric (individual salaries are never in the published data) |

Every rule was attacked on purpose: `docs/privacy_break_it.md`.
""")
