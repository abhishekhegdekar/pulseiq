# PulseIQ

Workforce analytics and BI cockpit for **Zenith Nova Technologies** (fictional client, part of Aura Workforce).
PulseIQ loads people, payroll, finance and team data into a validated star-schema warehouse, guards it with
automatic quality checks, defines every company metric once, and serves it on a live dashboard, an API and a board pack.

| Live | Link |
|---|---|
| Dashboard (public) | [pulseiq-zenith.streamlit.app](https://pulseiq-zenith.streamlit.app) |
| Metrics API (public) | [pulseiq-metrics-api-fqfz.onrender.com](https://pulseiq-metrics-api-fqfz.onrender.com) · interactive docs: [pulseiq-metrics-api-fqfz.onrender.com/docs](https://pulseiq-metrics-api-fqfz.onrender.com/docs) |
| Latest release | [`v1.0.0`](RELEASE_NOTES.md) · board pack: [docs/board/PulseIQ_Board_Pack.pptx](docs/board/PulseIQ_Board_Pack.pptx) |

Data: fictional training data. The live site and API serve aggregates only; groups under the minimum size are hidden.
Free hosting sleeps when idle: the first visit after a quiet spell takes about a minute to wake up.

## Screenshots

![PulseIQ home: Sep 2026 at a glance, where to start, and the data quality of the latest load](docs/images/home.png)

| Attendance and leave | Payroll cost |
|---|---|
| ![Attendance rate by month against the 94% target, holiday months marked, department heatmap](docs/images/attendance-and-leave.png) | ![Employer cost by month split into fixed and variable pay, cost per employee and cost by department](docs/images/payroll-cost.png) |
| **Profit and loss** | **KPI explorer** |
| ![Revenue against expenses for 18 months, margin trend and the P&L table](docs/images/profit-and-loss.png) | ![Self-service KPI explorer: pick a metric, level and month, with role-based access](docs/images/kpi-explorer.png) |

## Phase 1 status (tag `phase-1`)
| Task | What it does | Proof |
|---|---|---|
| 1 ETL + data contracts | 29 files → `raw` → `staging` / `quarantine`, count summary | `python -m pipeline.etl`, `python -m tests.test_etl` |
| 2 Star-schema warehouse | `wh.*` with primary keys, SCD-2 joins via `employee_key` | `python -m pipeline.warehouse`, [docs/star_schema.md](docs/star_schema.md) |
| 3 Data quality gatekeeper | 14 checks, `dq.dq_results`, each check proven with a planted row | `python -m pipeline.dq_checks`, `python -m tests.test_dq_checks` |
| 4 Governed metric layer | 28 metric views + `metrics.metric_catalog`, small groups hidden | `python -m pipeline.metrics`, `python -m tests.hand_checks` |
| 5 Workforce dashboard | KPI cards, trend, departments, location tier, work mode, filters | `streamlit run app.py` |

## Phase 2 status (tag `phase-2`)
| Task | Page | What it does | Proof |
|---|---|---|---|
| 6 Attendance & leave | Attendance and leave | Attendance rate (working-day denominator), late arrivals, overtime, leave by type, holidays and long weekends marked, department heatmap, "which department explains a dip", 3 unusual months, 3 insights | `sql/t06_attendance.sql`, `tests/test_phase2.py` |
| 7 Attrition | Attrition | Exits by month and department, voluntary vs other, tenure at exit, rolling 12-month rate; separate **Predicted, not certain** section with risk by group only (min 10 people) | `sql/t07_attrition.sql`, numbers = M03/M04/M27 |
| 8 Team productivity | Team productivity | Written rules (cancelled excluded), velocity, completion, on-time, cycle time, blocked and reopened work, sprint selector, 2 teams verified by hand | `python -m tests.hand_checks_teams` (24/24), [docs/team_hand_checks.md](docs/team_hand_checks.md) |
| 9 Payroll cost | Payroll cost | Gross, net, employer cost, cost per employee, trend, departments, job levels; **reconciled 18/18 months** with the answer key, excluded rows listed | `python -m pipeline.reconcile_payroll`, [docs/payroll_reconciliation.md](docs/payroll_reconciliation.md) |
| 10 Budget & KPI targets | Budget and KPI targets | Variance = actual − budget (+ = overspend), traffic lights, ranking, 2 recommendations, 4 KPIs vs `kpi_targets` | `python -m tests.hand_checks_budget` (3/3) |

## Phase 3 status (tag `phase-3`)
| Task | Page | What it does | Proof |
|---|---|---|---|
| 11 P&L and expenses | Profit and loss | Revenue, expenses and margin by month, P&L table with a month selector, expenses by category, top 10 vendors, 3 findings; group accounts never counted | 6/6 checks inside the books tie; 12 of 18 months tie exactly to the answer key, 6 explained (key revenue includes interest income, plus the June 2026 posting) ([docs/finance_tieout.md](docs/finance_tieout.md)) |
| 12 Receivables and cash | Receivables and cash | Open = SENT, OVERDUE, PARTIALLY_PAID; ageing buckets, days to pay by client, collections priority, cash in vs cash out | 5/5 checks tie, buckets = ledger receivables |
| 13 Department impact | Department impact | One row per department and month; cost, overtime and attrition on one chart; aggregate first, then join | 198 rows; 13 of 17 columns match the PQ-13 reference on every row, the 4 task columns differ only by the 20 quarantined tasks, each gap explained ([docs/department_reconciliation.md](docs/department_reconciliation.md)) |
| 14 AI signals | AI signals | Anomalies ranked by money at risk, forecast with 80% band, every chart labelled AI-generated; no forecast month has an actual yet, so a labelled backtest of the same method measures error | Backtest reproduces all 6 feed forecasts |
| 15 Executive scorecard | Executive scorecard | 8 KPIs with value, target, trend and status, month selector, links, prints on one A4 sheet | Every value traced to a metric view; no colour without an official target |

## Phase 4 status (release `v1.0.0`, tag `phase-4`)
| Task | What it does | Proof |
|---|---|---|
| 16 Report builder & release candidate | `build_report.py` makes a 5-section PDF + Excel pack for any month with one command, stamped with period, trend window and data cut-off; scheduled monthly on GitHub Actions; every library pinned; a new department is handled (found and fixed 2 silent-drop bugs) | `python -m tests.test_new_department` (5/5), [docs/clean_machine_test.md](docs/clean_machine_test.md), [docs/release_notes_v1.0.0-rc1.md](docs/release_notes_v1.0.0-rc1.md) |
| 17 Go-live | Public dashboard on Streamlit Community Cloud reading a public release of aggregates only (`data/published`, 0.66 MB); settings in the secret store; daily refresh that rebuilds, attacks and republishes; landing page, grouped menu, cut-off on every page | [docs/go_live.md](docs/go_live.md) (hosting comparison and choice), `python -m pipeline.publish` |
| 18 KPI explorer with privacy | 9 metrics, company → department → team, 4 roles from `demo_users.csv` with hashed sign-in; small groups AND their complements hidden in the data; found and fixed a leak that showed one person's salary by subtraction | `python -m tests.test_privacy` (15/15), `python -m tests.test_explorer_roles` (19/19), [docs/privacy_break_it.md](docs/privacy_break_it.md) |
| 19 Metrics API and lineage | FastAPI: 5 metrics with value, definition, source, lineage and freshness; lineage diagrams generated from one module and checked against the warehouse | `python -m tests.test_api` (37/37), [docs/api.md](docs/api.md), [docs/lineage.md](docs/lineage.md) |
| 20 Board pack and handover | 10-slide board pack rebuilt from the metric views (5 findings, 3 decisions, 1 recommendation not given yet); reconciliations and quality checks re-run on the live data; release notes | `python board/build_board_pack.py`, `python -m pipeline.check_live` ([docs/live_data_checks.md](docs/live_data_checks.md)), [RELEASE_NOTES.md](RELEASE_NOTES.md) |

## Tech stack
Python 3.12 · DuckDB · pandas · Streamlit · Plotly · matplotlib + ReportLab (PDF) · openpyxl (Excel) · GitHub Actions

## Set up and run it (about 5 minutes)
You need **Python 3.12** and **Git**. Other versions: the code runs on 3.11 to 3.15, but every library version in
`requirements.txt` is only guaranteed to have a ready-made install for 3.12 on Windows, macOS and Linux (see Troubleshooting).

```bash
# 1. Get the code (the data files come with it)
git clone https://github.com/abhishekhegdekar/pulseiq.git
cd pulseiq

# 2. A private Python environment for this project
python3.12 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
python --version                     # should say Python 3.12.x

# 3. The exact library versions
pip install -r requirements.txt

# 4. Build the warehouse from the CSV files (about 10 seconds)
python run_pipeline.py               # ends with: PIPELINE FINISHED

# 5. Check it
python -m tests.test_phase3          # ends with: 23 of 23 Phase 3 checks passed.

# 6. Open the dashboard
streamlit run app.py                 # then open http://localhost:8501

# 7. Make the monthly report pack (in a second terminal, with the venv active)
python build_report.py               # files appear in reports/

# 8. Optional: what the live site serves, and the API
python -m pipeline.publish           # writes the public release to data/published/
PULSEIQ_DATA_SOURCE=published streamlit run app.py    # the dashboard exactly as the live site shows it
uvicorn api.main:app --reload        # API on http://127.0.0.1:8000/docs
```

**Sign-in for the KPI explorer** (optional; without it everyone gets the guest view): copy
`.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` (Git ignores it), then run `python -m dashboard.auth`
once per demo user and paste each printed line under `[auth]`.

`run_pipeline.py` steps 5 to 7 compare with the course answer keys in `04_Validation_Vault/`. That folder is never
committed, so on a fresh copy those steps print "not found" and are skipped. This is expected, not an error.

## Monthly report pack (Task 16)
```bash
python build_report.py                    # latest complete month (the data cut-off month)
python build_report.py --month 2026-03    # any month that has data
python build_report.py --list             # which months can be built
python build_report.py --format pdf       # only the PDF (or: xlsx)
```
Output: `reports/PulseIQ_Monthly_Pack_YYYY-MM.pdf` and `.xlsx` (the folder is not committed).

| # | Section | Chart / table | Metric views |
|---|---|---|---|
| 1 | Company scorecard | 8 KPIs: value, target, status word, last month, trend, source | `t15_scorecard` |
| 2 | Headcount and attrition | 12-month headcount line with hires and exits; department table | `m01_headcount_company`, `m02_m03_hires_exits_company`, `m05_attrition_rate_rolling_12m_company`, `t13_dept_month` |
| 3 | Payroll cost vs budget | Variance % by department; budget table | `t10_budget_vs_actual`, `t10_budget_vs_actual_company` |
| 4 | Profit and loss | Revenue, expense and net profit for 12 months; P&L table | `t11_pnl_month` |
| 5 | Cash and receivables | Net cash, bank balance and DSO; cash table | `t12_cash_month`, `m20_dso` |

**Stamp on every pack:** report period, trend window, data cut-off, when the data was loaded, data-quality result,
generation time and release version. The cut-off is not typed by hand: `metrics.t16_report_stamp` takes the last
day for which every monthly feed (payroll, headcount, attendance, closed ledger periods) has data.

**Schedule:** `.github/workflows/monthly_report.yml` runs at 09:00 India time on the 3rd of every month on a fresh
GitHub machine, builds the warehouse and the pack, and keeps it as a download (Actions → run → Artifacts, 90 days).
It can also be started by hand with any month. `.github/workflows/tests.yml` runs every test on each pull request.

**Safety:** the pack reads only `metrics.*` and `dq.*`, opens the database read-only, keeps small groups hidden,
and refuses to build if a BLOCK-level quality check failed or the month is after the cut-off.

## Live product (Tasks 17-19)
* **Hosting:** dashboard on Streamlit Community Cloud, API on Render's free web service, both deployed from this
  repository; why, and what a paid plan would change: [docs/go_live.md](docs/go_live.md).
* **Data on the live site:** only `data/published/` (governed views, small groups and their complements hidden, no
  person-level rows, no answer-key data). `pipeline/datasource.py` picks the warehouse locally and the release on a host.
* **Refresh:** `.github/workflows/refresh_data.yml`, daily 06:15 India time and after merges; rebuild → quality gate →
  publish → privacy attacks → commit only if the data changed → hosts redeploy.
* **Roles in the KPI explorer:** guest and executive see the company; a manager sees their own team (no pay); HR sees
  every level for people metrics and pay by team only in their own department; admin sees every aggregate.
* **API:** `/metrics`, `/metrics/{id}`, `/metrics/{id}/history`, `/freshness`, `/health`; examples in [docs/api.md](docs/api.md).

## Troubleshooting
| Message | Fix |
|---|---|
| `Sign-in is not set up on this copy` | Add the `[auth]` hashes to `.streamlit/secrets.toml` (see above) or the host's secret store. |
| `Published data unchanged ... Nothing to commit.` | Not an error: the release already matches the warehouse. |
| The live page or API is slow the first time | Free hosting sleeps when idle; the first visit wakes it (about a minute). |
| `No matching distribution found for duckdb==1.5.6` | Your Python is too new or too old for the pinned build. Use Python 3.12 (`python3.12 -m venv .venv`). |
| `Could not set lock on file ... pulseiq.duckdb` | The dashboard is open. Stop Streamlit (Ctrl+C), run the pipeline, start it again. |
| `No database yet` / `No database at ...` | Run `python run_pipeline.py` first. |
| `... is after the data cut-off` | That month has no complete data yet; `python build_report.py --list` shows the months you can build. |

## Architecture
```
03_Data/csv/*.csv
   │  pipeline/etl.py         contracts: type, empty, allowed values, format, range, unique
   ▼
raw.*  ──►  staging.*  (passed)          quarantine.*  (failed + reason)      audit.etl_*  (counts, run log)
   │  pipeline/warehouse.py   primary keys, employee_key point-in-time lookups, orphan check, reconciliation
   ▼
wh.*   (star schema: 11 dimensions, 14 facts/targets)
   │  pipeline/dq_checks.py   14 checks → dq.dq_results, dq.dq_exceptions (bad record ids)
   ▼
clean.*  (wh minus excluded rows)  ──►  metrics.*  (28 governed metric views, min group size)
   │
   ▼
metrics.*  ──►  build_report.py (monthly PDF + Excel)  ·  board/build_board_pack.py (board deck)
   │  pipeline/publish.py     aggregates only, complementary suppression, byte-stable files
   ▼
data/published/*.parquet  (public release, committed; refreshed daily by GitHub Actions)
   │
   ├──►  app.py + pages/   live dashboard (Streamlit Community Cloud) - reads ONLY metrics.* and dq.*
   └──►  api/main.py       Metrics API (Render) - 5 metrics with definition, source, lineage, freshness
```

## Folder map
| Path | Contents |
|---|---|
| `pipeline/` | contracts, ETL, warehouse, quality checks, metric builder, public release (`publish.py`), data source switch, lineage, live checks |
| `api/` | Metrics API (FastAPI); `render.yaml` deploys it |
| `board/` | board pack builder; the deck is in `docs/board/` |
| `config/` | department / team of each demo user |
| `data/published/` | the public release the live site and API read (committed, refreshed by the bot) |
| `sql/metric_views.sql` | every metric definition |
| `sql/tNN_*.sql` | task views (t06 attendance ... t15 scorecard, t16 data cut-off, t18 explorer and roles), built on the metric layer |
| `tests/` | ETL tests, "testing the tests" for all 14 checks, hand checks, Phase 2/3 tests, new department, privacy attacks, roles, API |
| `build_report.py`, `reports/` | Task 16 monthly pack builder; its output folder (not committed) |
| `.github/workflows/` | tests on every pull request, scheduled monthly pack, daily data refresh |
| `requirements.txt`, `requirements-lock.txt` | pinned libraries; full lock of every sub-dependency |
| `app.py`, `pages/`, `views/`, `dashboard/` | the web app |
| `docs/` | ER diagram, contract notes, decisions (Phases 1 to 4), quality notes, hand checks, reconciliations, go-live, privacy break-it notes, API, lineage, live-data checks, demo plan, board pack |
| `03_Data/`, `05_Starter/` | kit data and starter files (unchanged) |

## How I verified it works
* Every table: rows in = passed + quarantined (29/29); pipeline re-runs without doubling anything.
* 38 key relationships checked, 0 unexplained orphans; warehouse row counts equal Task 1 output.
* 14/14 quality checks proved they fail on a planted bad row; 11/11 planted issues in the dataset found.
* 28/28 metric views return data; 5 metrics re-calculated by hand.
* Phase 2: 22 task views return data; `python -m tests.test_phase2` re-calculates them a second way (17/17);
  2 teams (24 numbers) and 3 budget department-months verified by hand from the raw CSVs; payroll reconciles
  18/18 months; DQ-C14 confirms no group under the minimum size in any view.
* Phase 3: `python -m tests.test_phase3` reaches the numbers a second way, often straight from the raw CSV files (23/23).
* Phase 4: the pack builds for all 18 months; `python -m tests.test_new_department` runs the whole pipeline and the pack
  on data with a new department (5/5); the two fixes leave every existing view identical (compared row by row);
  a fresh clone on Python 3.12 runs from this README alone ([docs/clean_machine_test.md](docs/clean_machine_test.md)).
* Phase 4 (17-20): all 13 pages render from the public release alone; 15 privacy attacks find no leak (5 of them found
  real leaks before the fix, `python -m tests.privacy_before_fix`); 19 role checks drive the explorer as each user;
  37 API checks compare every value with the warehouse and run every documented example; the explorer equals the
  governed views for every shown department-month; the live release reconciles to the answer keys (payroll 18/18,
  finance 12 tie + 6 explained, departments 162 rows) and is byte-identical to a rebuild from the checked warehouse.

## Limitations and next steps
* Forecast accuracy (M28) waits for actuals after Sep 2026. Until then the AI signals page shows a backtest, labelled as my own calculation.
* Revenue, margin and DSO have no official target, so the scorecard shows no colour for them.
* The calendar dimension ends in Dec 2026; forecasts for 2027 join on `forecast_month`.
* Roles apply in the KPI explorer; the other 11 pages show department-level aggregates to everyone (small groups
  and their complements hidden). Sign-in uses demo passwords, not company single sign-on.
* Free hosting sleeps when idle (dashboard after 12 hours, API after 15 minutes). Known limits: [RELEASE_NOTES.md](RELEASE_NOTES.md).
* The attrition model's scores are from one date, so predictions cannot yet be checked against who actually left.
