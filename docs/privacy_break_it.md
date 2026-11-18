# Task 18 - Self-service KPI explorer: roles, privacy and break-it notes

Page: **KPI explorer** (`pages/12_KPI_Explorer.py`) · data: `metrics.t18_explorer` (`sql/t18_explorer.sql`) ·
roles: `dashboard/roles.py`, `metrics.t18_role_access` · sign-in: `dashboard/auth.py` · public release: `pipeline/publish.py`

## 1. What may be explored, and by whom

**Metrics (9), each the same number as its governed view at company and department level**

| Id | Metric | Family | Minimum group (metric_dictionary) | Same number as |
|---|---|---|---|---|
| M01 | Headcount | people | 5 people | `metrics.m01_headcount` |
| M03 | Exits | people | 5 people | `metrics.m03_exits` |
| M05 | Attrition rate, rolling 12 months | people | 10 people | `metrics.m05_attrition_rate_rolling_12m` |
| M13 | Attendance rate | people | 5 people | `metrics.t06_attendance_dept_month` |
| M09 | Payroll cost (employer cost) | pay | 5 people paid | `metrics.t09_payroll_dept_month` |
| M10 | Cost per head | pay | 5 people paid | `metrics.t09_payroll_dept_month` |
| M11 | Overtime share of pay | pay | 5 people paid | `metrics.m11_overtime_share` |
| M22 | Task completion rate | delivery | 5 tasks | `metrics.m22_task_completion_rate` |
| M23 | On-time delivery rate | delivery | 5 done tasks | `metrics.m23_on_time_delivery_rate` |

**Dimension:** the organisation, drilled company → department → team. A person's team is the delivery team they
work tasks for (every person works for exactly one); people with no tasks, mostly department heads, form
"Not in a delivery team" inside their department, so teams always add up to their department (checked: 198 of 198).

**Roles** (from `05_Starter/demo_users.csv`; the department or team of each demo user is in `config/demo_user_scope.csv`)

| Role | demo_users.csv says | People metrics | Pay metrics | Delivery metrics |
|---|---|---|---|---|
| Guest (not signed in) | - | Company | Company | Company |
| EXECUTIVE | Company-level KPIs only, no individual or small-group data | Company | Company | Company |
| MANAGER (ML Services) | Own team metrics only | Own team | none | Own team |
| HR (Human Resources) | People and payroll aggregates; salary detail only for own department | Company, department, team | Company, department; team only in own department | Company, department |
| ADMIN | Everything, including salary-level data | All levels | All levels | All levels |

*Admin and salary-level data:* individual salaries are never part of the published release, so on the live site
Admin sees every aggregate level. Salary-level rows exist only in the internal warehouse.

**Why managers get no pay metrics:** a team's total pay divided by a team of 6 is close to one person's pay, and pay is
an HR matter. A manager sees headcount, exits, attrition, attendance and delivery for their own team.

Sign-in: passwords are stored only as salted PBKDF2 hashes in the host's secret store (`[auth]` in Streamlit Secrets,
or `.streamlit/secrets.toml` locally, which Git ignores). After 5 wrong passwords the form locks for the session.

## 2. Break-it notes: what I tried, what leaked, what I changed

| # | Attack | Before | Fix | After |
|---|---|---|---|---|
| 1 | **Company total minus departments.** Executive Office (1 person) is hidden, but the company total and all 10 other departments were shown. | **Leak:** Sep 2026 payroll ₹5,55,19,622 − ₹5,50,14,384 = **₹5,05,238, one person's pay**. The same worked for headcount, exits, attendance, budget, every month. | Complementary suppression: a second department (the smallest, Legal & Compliance) is hidden with it, in every department view of the public release and in the explorer. | Difference = ₹20,68,622 for 12+ people combined; no single group can be isolated |
| 2 | **Company total minus job levels** (payroll by level) | **Leak:** L7 = 1 person (the same ₹5,05,238) | Smallest visible level (L6) left out with it | No single level can be isolated |
| 3 | **Department minus location tiers / work modes** | **Leak** in many department-months: e.g. Product & Design, Jan 2020, the one hidden Tier 2 group = department − Tier 1 − Tier 3 | Per department and month, if one tier/mode is hidden, the smallest visible one is left out too | 0 cases |
| 4 | **Attrition-risk groups** (predictions about people) | **Leak:** one job level hidden under the total | Same rule per group type | 0 cases |
| 5 | **Explorer: department minus teams.** In most departments "Not in a delivery team" is 1-2 people (the head). | Would leak in the first draft: Sales has one team + its head, so team = department − head | The explorer applies the same rule inside every department; if a department is hidden, all its teams are hidden | e.g. Product & Design: the 1-person group **and** Design Systems hidden; Product Squad shown |
| 6 | **Pick filters that leave 1 or 2 people** | - | - | All **1,233** real groups of 1-2 people (any metric, month, level) are hidden |
| 7 | **Edit the link** (bookmark with `level=Team&metric=M09`) as a guest | - | The link only presets choices; role rules are applied to the data before drawing | Falls back to company level; no team row reaches the page |
| 8 | **Manager opens a pay link** | - | Pay metrics are not in the manager's list | Pay metric not offered |
| 9 | **Wrong passwords** | - | Hashed passwords, constant-time compare, lock after 5 tries | Stays guest |
| 10 | **Look for people in the published files** | `dq.v_dq_latest.example` held employee ids (e.g. "duplicate of EMP-0194") | Column dropped from the release; `dq.dq_exceptions` and answer-key tables never published | No employee id or name in any of the 86 files |
| 11 | **Hidden values in the data** | - | Hidden rows are written with NO value and NO exact group size | A download or API call cannot reveal them |

Before/after proof: `python -m tests.privacy_before_fix` builds a release without the second rule in a temporary folder
and runs the attacks: **5 of 15 find a leak**. On the real release: `python -m tests.test_privacy` → **15 of 15 find
none**. Roles: `python -m tests.test_explorer_roles` drives the real page as each user → **19 of 19**.

**What I learned:** hiding small groups is not enough. Any total shown next to its parts is an equation, and one
unknown in an equation is not hidden. The first version of PulseIQ (Phases 1-3) had this leak on every department
page; it was found only by attacking the data on purpose.

**Not covered (stated honestly):** differencing across months (headcount this month vs last month plus hires and
exits) and across different dimensions of the same people at once. The groups involved are all at least the minimum
size, the data is aggregated by month, and the release holds no person-level rows.

## 3. Think for yourself: a manager has a team of 3. Should they see attrition for their team?

**No.** With 3 people, one exit is 33% attrition and the manager knows exactly who left, so the "rate" is a statement
about one person, and on a team view it is visible to anyone who can open that team. The metric dictionary sets the
minimum group for attrition at **10** because rates on small groups are both identifying and meaningless (one person
moves the number by 33 points). The explorer hides it and says why ("fewer than 10 in the group"). The manager should
look at the **department** rate and talk to HR about their own team, where retention is handled person by person,
not by a dashboard.
