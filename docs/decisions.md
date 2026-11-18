# "Think for yourself" answers (Phase 1)

## Task 1 - A feed arrives with a new, unexpected column. Stop, warn or ignore?
**Warn and continue, but do not load the new column.** The rows are still good for the columns we
promised, so stopping would block every dashboard for a column nobody uses yet. Ignoring it silently
is also wrong: the source changed and someone must decide what the column means. So the pipeline
keeps it in `raw` (nothing is lost), writes a warning to `audit.etl_warnings`, and passes only the
contracted columns to `staging`. The opposite case is different: if a **promised column is missing**,
the pipeline **stops**, because every metric built on it would be wrong. Both behaviours are proven
in `tests/test_etl.py`.

## Task 2 - A person moved from Sales to Support in July. Whose cost is their June pay?
**Sales.** Cost belongs to the department the person was in **during the month the pay was earned**.
June's payslip carries the `employee_key` of the June version of the person (Sales), so joining through
`employee_key` puts it in Sales; July onwards uses the new version (Support). Joining on `employee_id`
with the *current* row would wrongly move all past cost to Support.
Rule: *a fact is assigned to the dimension version valid at the fact's date (month end for monthly facts;
for a leaver, the last version, which ends on the exit date).*

## Task 3 - Which checks stop the load, which only warn?
| Action | Checks | Why |
|---|---|---|
| **BLOCK** (stop, no dashboard refresh) | C02 Ledger balanced, C13 Pipeline freshness, C14 Minimum group size | An unbalanced ledger makes *all* finance numbers wrong; stale data is invisible to readers; a privacy leak cannot be undone once seen. None of these can be fixed by removing a few rows. |
| **EXCLUDE_ROWS** (critical but isolated) | C03 Duplicate payroll, C04 Orphan employees, C05 Attendance after exit, C07 Invoice arithmetic, C09 Task dates, C11 Stale AI scores | The bad rows are known by id. Removing them gives correct totals, so stopping everything would punish good data. |
| **ALERT** (critical, report to owner, keep loading) | C01 Payroll = ledger, C12 Overlapping history | A month-level gap or a 10-day overlap in 2012 cannot be removed row by row; the owner must fix the source. C12 touches no fact (payroll starts 2025). |
| **WARN** | C06 Unpaid leave, C08 Expense arithmetic, C10 Leave dates | Small, visible, low impact on Phase 1 metrics. |

## Task 4 - Attrition %: divide by start, end or average headcount?
Engineering, Sep 2026: 2 exits, 160 at start, 167 at end.
* start: 2 / 160 = **1.25%** · end: 2 / 167 = **1.20%** · average: 2 / 163.5 = **1.22%**

Company, Sep 2026: 3 exits, 427 at start, 441 at end -> 0.70% / 0.68% / 0.69%.

**Monthly (M04): start headcount** - it is the official definition, and the people who *could* leave this
month are the ones who were here at the start (new joiners mostly cannot). Dividing by the end inflates
the denominator in growing months and makes attrition look better.
**12-month headline (M05): average headcount** - over a year the team changes a lot, so the average is the
fair base. The gap between the three grows when a department is growing fast or is small.

## Task 5 - Colours: what does each one mean?
| Colour | Meaning |
|---|---|
| Blue `#2a78d6` | the main measure: people we have / people joining, and the highlighted (largest) group |
| Orange `#eb6834` | people leaving (exits) |
| Grey `#a3a29c` | context: every bar that is not the point of the chart |

Three colours, each with one meaning. Department bars are not rainbow-coloured, because a different colour per
department would mean nothing.

---

# "Think for yourself" answers (Phase 2)

## Task 6 - After a dip, check the biggest department or the one that changed most?
**Both, in that order, using one number: contribution = share of working days × change in rate.**
The company rate is a weighted average, so a big department moves it most: in May 2026 Engineering (38% of
working days) fell only 1.5 pts but explained -0.56 of the company's dip, more than any other department.
But size can hide a local problem: Legal & Compliance fell 11.4 pts (only 2% of days, -0.25 pts contribution).
So the page ranks departments by contribution (what moved the company number) and also shows each one's own
change (what may need a manager's attention). Before either, check the calendar and the leave chart: most dips
here are leave around holidays, not absence.

## Task 7 - A department has only 4 people. What do you show, and why?
**Not its own row - only its contribution to bigger totals.** With 4 people, "1 exit" or "1 High-risk person"
points at someone everyone in the team can name, and a 25% swing from one person is noise, not a trend.
So: exits by department-month need 10 people at the start of the month (M04), tenure at exit by department needs
5 leavers in the window, and risk groups need 10 people (M27). The 4 people still count in every company total,
and the page says how many people are in hidden groups. If HR needs the detail, it is a conversation with the
manager, not a dashboard tile. (Executive Office, 1 person, is handled exactly this way.)

## Task 8 - Team A has the best velocity but the most reopened tasks. Which team is healthier?
**Usually the team with slightly lower velocity and less rework.** Velocity counts a task as Done the first time;
a reopened task comes back and is paid for twice, often by someone else (QA, support, the customer). So high
velocity plus many reopens means part of that speed is borrowed. I would not decide on two numbers, though: check
(1) whether the reopens are a few big bugs or many small ones, (2) whether the team's work type is riskier
(a payments team reopens more than a design-system team), and (3) whether on-time and blocked work are also fine.
In our data Product Squad has the most points per person (6.29 a sprint) but reopens 4.1% of tasks against 3.9%
for the median team, while QA Automation completes 96.5% with 0.7% blocked and 3.2% reopened: QA Automation is the
healthier team, even with fewer points per person.

## Task 9 - How would you tell a finance head that 4 rows in the data were wrong? (3 calm sentences)
"Payroll for all 18 months now matches the reference totals exactly. To get there we set aside four payroll lines:
two were duplicate copies of a payslip and two belonged to employee ids that are not in the HR master. I have listed
them with their payroll runs so your team can confirm with HR and fix the source, and separately June's ledger has
a ₹18,450 posting that should be reviewed."

Why this wording: lead with the result (it reconciles), say exactly what was removed and why in plain words,
no blame, and hand over a concrete next step with the evidence attached.

## Task 10 - Sign rule, traffic lights, and a budget never updated after a hiring freeze
**Sign rule:** variance = actual − budget, so **positive = overspend**. I chose it because the dashboard's question
is "where are we spending more than planned?", and a positive number for "more" is what a non-finance reader
expects. It is printed at the top of the page and in the column title ("+ = over").

**Traffic lights:** targets come from `kpi_targets`; it has no bands, so I wrote one tolerance per KPI
(e.g. attendance amber = up to 2 pts below target, payroll amber = up to 2% over budget) and show the rule table
on the page. Missing target = "No target", suppressed small group = "Hidden", never a guessed colour.

**Hiring freeze:** a budget built for people who were never hired makes every department look under budget and
can hide a rising cost per person. I would (1) label it "original plan (pre-freeze)", (2) add a re-forecast
(current headcount × current cost per person) and show variance against both, (3) split variance into a
headcount effect and a rate effect, so "cheaper because we could not hire" is not reported as a saving.

# "Think for yourself" answers (Phase 3)

## Task 11 - Revenue grew but margin fell. List 3 causes and the data that would prove each.
**It happened here:** from Mar to Apr 2026 revenue rose 11.4% (₹7.49 Cr to ₹8.34 Cr), but margin fell from 20.7% to 13.7%.

| Possible cause | Data that would prove it |
|---|---|
| Payroll grew faster than revenue, for example a bonus month | Payroll as % of revenue by month (74.5% in Apr 2026, 68.4% overall) and the variable pay column |
| A one-off cost, or a cost booked in the wrong month | Ledger lines by account and date. An ₹18,00,000 Professional Fees accrual was booked on 31 Mar and reversed on 1 Apr, which distorts both months |
| Revenue came from lower-margin work, or vendor costs rose | Revenue by service line and client, and vendor spend by category |

Over a longer view the trend is healthy: first-half revenue rose 20.9% year on year and margin rose from 16.4% to 19.0%. So I read a one-month fall as a question to check, not a problem.

## Task 12 - A big client always pays at 75 days. Is that a risk?
**It depends on the agreed terms and on how much cash depends on that client.** Paying at 75 days on 75-day terms is a cash-planning fact. Paying at 75 days on 45-day terms is a late payer, and it ties up cash.

Our closest case is Vaigai Foods & Beverages: ₹8.42 Cr billed and paid, on 45-day terms, paying in 77.4 days on average. With ₹29.10 Cr in the bank this is not a danger today, but it is the kind of client to watch. I would ask finance:
1. What are the agreed terms, and do we charge for late payment?
2. Is the 75 days steady, or creeping up?
3. Is the delay a dispute, or just their payment cycle?
4. How much of our open receivables sits with this one client?

## Task 13 - Overtime is high where attrition is high. Does overtime cause attrition?
**The chart cannot prove that, and our data does not even show the pattern clearly.** Across the 4 overtime-eligible departments with attrition shown for all of the last 12 months, the link runs the other way (correlation −0.51), but 4 points are far too few to trust. Customer Support has the highest overtime share (2.8%) and only 5.7% attrition. Product & Design has 23.7% attrition with no overtime pay.

Other explanations: people leave and the rest cover their work (reverse cause), a hard manager or shift pattern drives both (a third cause), or only some roles can earn overtime (eligibility). To test it I would check whether overtime rises before exits or after, compare leavers and stayers in the same team, and read the exit reasons.

**Join order:** headcount is the spine, with one row per department and month. Payroll, attendance, leave and tasks are each summed to that grain first, then LEFT JOINed on month and department, so no row can multiply. I check that totals are equal before and after the join.

**Which month does a sprint's work belong to?** The reference puts tasks in the month the sprint **starts**, so Task 13 does too. I tested the start, end, due, created, started and completed dates against the reference, and only the sprint start month fits. Task 13 leaves out the 20 quarantined tasks and the reference counts them, so each remaining gap must equal those tasks exactly.

Task 8, Task 10 and the scorecard's task completion keep the sprint **end** month from Phase 2, because a sprint is complete when it ends. A sprint that crosses two months can therefore sit in different months on different pages.

## Task 14 - Forecast error was 12% last month. Is that good?
**A single number cannot say. I need to know what it beat, and what depends on it.** I would ask:
1. What would a simple guess have scored? A forecast must beat "next month equals last month".
2. How far ahead was it made? One month ahead and six months ahead are different tests.
3. Is the error usually this size, or was it one bad month?
4. What decision uses it? 12% may be fine for a rough hiring plan and too much for a budget.

Our backtest shows why this matters. Trained through Sep 2025, the method averaged 6.14% error and lost to the naive guess (1.85%), because hiring had stalled and the trend line kept climbing. Trained through Mar 2026 it averaged 1.97% and beat the naive guess (2.95%). On headcount of about 400 people, 12% would be a miss of nearly 50 people, so I would not call it good here.

## Task 15 - The 8 KPIs, and which 3 to remove if only 5 are allowed
| KPI | Why a founder needs it |
|---|---|
| Revenue | Is the business growing? |
| Operating margin | Does that growth make money? |
| Days sales outstanding | Is profit turning into cash, or stuck with clients? |
| Payroll cost vs budget | Payroll is over 80% of all cost, so it is the main thing leaders control. |
| Attendance rate | Is the delivery capacity we pay for really available? |
| Overtime share | Is the team being stretched in a way that costs money? |
| Monthly attrition | Are we keeping the people the business depends on? |
| Task completion | Is planned work actually getting delivered? |

**If only 5 are allowed, I remove:**
1. **Attendance rate:** it had no red month in 18, and problems show up in delivery anyway.
2. **Overtime share:** it was green in all 18 months and is about 0.35% of cost.
3. **Task completion:** it was also green in all 18 months and comes from a sample feed.

They stay on their detail pages. That keeps revenue, margin, DSO, payroll vs budget and attrition: growth, profit, cash, the largest cost and people.

---

# "Think for yourself" answers (Phase 4)

## Task 16 - What would break if next month's data had a new department? (tested)
I did not guess: `tests/test_new_department.py` copies the data, creates D11 "Partner Success" on 1 Sep 2026, moves
8 people into it from Customer Support, and runs the whole pipeline and the report. Finance has not added D11 to the
budget or KPI targets yet, as in a real first month.

**Before the fix, 1 of 5 checks passed, and nothing crashed. That was the problem.**
1. The data contracts listed D00-D10 by name, so all 17 D11 rows (department, employee history, payroll) were
   quarantined. Rs 5.71 L of September payroll disappeared and the pipeline still printed PIPELINE FINISHED.
2. Budget vs actual started from the budget table, so even after fix 1, a paid department with no budget line
   would vanish from the department table and the company payroll total.
3. The Budget page would have crashed on the unknown status and the empty variance.

**What I changed:** the contracts check the code format (`D` + 2 digits) and leave "does it exist?" to the warehouse
orphan check, which already covers every department link, so a typo like D99 is still caught. Budget vs actual
joins payroll FULL, so unbudgeted spend shows as `No budget` and stays in the company total. The Budget page and
the pack show "no budget" instead of a number. After the fix: 5 of 5, and every existing view is identical row by row.

**What I did not change:** nothing is hard-coded in the report (departments come from the views, colours come from
the status), so the pack itself needed no change. A new department under 5 people would be hidden in the department
tables but counted in the company totals, the same as Executive Office today.

**Lesson:** the dangerous failure is not a crash, it is a total that is quietly too small. A fixed list of allowed
values is right for things that never change (Y/N, leave types); for business lists that grow (departments, clients)
the rule should be "exists in the dimension", checked where a failure is loud.

## Task 16 - Which 5 sections in the monthly pack, and why
Scorecard first (the 2-minute read), then one section each for people, the largest cost (payroll vs budget),
profit, and cash. That covers the playbook's "payroll, finance, people facts" and matches the 5 KPIs I kept in Task 15.
Attendance, teams and AI signals stay on the dashboard: they are for managers, not the monthly leadership pack.

## Task 16 - PDF or Excel?
Both, from the same data in one command. Leaders read a PDF (fixed layout, prints, cannot be edited by accident);
finance wants the numbers in Excel. Charts are drawn with matplotlib, not Plotly, because Plotly's image export needs
a browser engine that is slow and fragile on a server; matplotlib draws the same chart anywhere.

## Task 16 - Python version for the release
My Mac runs Python 3.15, but the pinned `duckdb==1.5.6` has no Linux install file for 3.15, so GitHub Actions and
hosting would fail. I standardised on Python 3.12 (supported by every pinned library on Windows, macOS and Linux) and
wrote it in the README. The clean-machine run is what showed this.

## Task 17 - The platform limits the file to 200 MB. What do you publish and what do you leave out?
I publish only the governed metric views and the latest quality summary: 86 small Parquet files, about 0.66 MB.
I leave out the raw files, the warehouse (63 MB) and every table with one row per person, payslip or invoice, plus
anything built from the course answer keys. The limit was never the reason: the live site needs aggregates, not rows,
so I would publish the same even with a 2 MB limit. If the release ever grew too big I would drop the oldest history
first, never a privacy rule. Full table: docs/go_live.md.

## Task 17 - Which host, and a paid plan or not?
Streamlit Community Cloud for the dashboard (runs the app as it is, deploys from our private repo, public link,
secret store) and Render's free web service for the API from the same repo. Both sleep when idle (12 hours / 15
minutes). For a training project a one-minute wake-up is fine; if managers depended on it every morning I would pay
for an always-on instance (Render from $7 a month), because a slow first page costs more than that in lost trust.

## Task 18 - A manager has a team of 3. Should they see attrition for their team?
No. One exit is 33%, the manager knows exactly who it was, and the number then says something about one person on a
screen others can open. The metric dictionary sets 10 as the minimum group for attrition; the explorer hides it and
says why. The manager looks at the department rate and talks to HR about their own team. The bigger lesson from
breaking it on purpose: hiding small groups is not enough when the total is shown too (Executive Office's single salary
could be worked out); fixed with complementary suppression. docs/privacy_break_it.md.

## Task 19 - A column is renamed in the raw feed. Which metrics break?
From the lineage (docs/lineage.md, generated from pipeline/lineage.py): `fact_ledger.account_code` or
`signed_amount_debit_positive` breaks revenue and DSO (and every P&L number); `fact_headcount_monthly.department_id`,
`exits` or `headcount_end` breaks headcount and attrition; `fact_payroll.employer_cost` or `employee_key` breaks payroll
cost. In practice none of them breaks silently: a renamed column is a missing contract column, so the ETL stops the
load (tested in tests/test_etl.py), the refresh fails loudly and the live site keeps the last good release.

## Task 20 - Which recommendation would you not give yet because the data is not strong enough?
"Spend retention money where the attrition model says risk is high." The model flags Customer Support as the
riskiest department (34% of people high risk), yet Customer Support has the lowest real attrition (5.6% over 12 months)
while Operations & IT (27%) and Product & Design (24%) lose the most people. The model is a baseline demo version
scored on one date, and we cannot yet check its scores against who actually left. Acting on it would send money to the
wrong department. I would act on the attrition we can measure and validate the model against real exits up to Mar 2027
first.
