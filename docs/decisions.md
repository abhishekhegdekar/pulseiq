# "Think for yourself" answers (Phase 1)

> These are my decisions. Rewrite them in your own words before the report: you must be able to defend each one in the demo.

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

## Task 11 - Revenue grew but margin fell. What could cause it?
Three causes to test: payroll grew faster than revenue (compare `payroll_pct_of_revenue` month by month); a bonus or one-off cost
landed in that month (check the ledger lines and accruals); lower-margin work replaced better work (compare revenue by service line and client).

## Task 12 - A big client always pays at 75 days. Is that a risk?
Not if the terms say 75 and the client is sound: then it is a cash-planning cost. It is a risk if the terms are shorter, the balance
is large against our cash, or the days are creeping up. I would ask finance what the agreed terms are, what credit limit applies,
and whether the delay is a dispute or just their payment cycle.

## Task 13 - Does overtime cause attrition?
The chart cannot prove it. It may run the other way (people leave, the rest cover), and a third cause may drive both. Customer
Support has the highest overtime share and low attrition, so it does not even hold everywhere. Test timing, and compare leavers
and stayers inside the same eligible team.

## Task 14 - Forecast error was 12% last month. Is that good?
It depends on what it beats. I would need the error of a naive forecast, the error in earlier months, how far ahead it was made, and
what decision depends on it. That is why the page compares the method with "next month equals last month".

## Task 15 - Only 5 KPIs. Which 3 go?
Remove attendance rate (stable, no red month in 18), overtime share (about 0.35% of cost) and task completion (sample feed). They
stay on their detail pages. Keep revenue, margin, DSO, payroll vs budget and attrition.

## Task 13 - Which month does a sprint's work belong to?
The reference puts tasks in the month the sprint **starts**, so Task 13 does too. I found this by testing start month, end month,
due date, created date and completed date against the reference; only the start month fits. Task 13 leaves out the 20 quarantined
tasks and the reference counts them, so each remaining gap must equal those tasks exactly.
Task 8, Task 10 and the scorecard's task completion keep the sprint **end** month from Phase 2, because a sprint is complete when it
ends. A sprint that crosses two months can therefore appear in different months on different pages, and only there.
