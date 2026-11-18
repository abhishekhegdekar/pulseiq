# PulseIQ release notes

Format: [Keep a Changelog](https://keepachangelog.com/). Versions: [semantic versioning](https://semver.org/).
PulseIQ is a workforce, payroll and finance analytics product for Zenith Nova Technologies (**fictional training
data**), built in four phases from 29 raw CSV files to a live dashboard, an API and a board pack.

## [1.0.0] - first full release

Live: dashboard [pulseiq-zenith.streamlit.app](https://pulseiq-zenith.streamlit.app) · Metrics API [pulseiq-metrics-api-fqfz.onrender.com](https://pulseiq-metrics-api-fqfz.onrender.com) ([docs](https://pulseiq-metrics-api-fqfz.onrender.com/docs)).

### What is included
| Area | What you get | Where |
|---|---|---|
| Data foundation | ETL with data contracts (29 files → staging / quarantine), star-schema warehouse, 14 quality checks run on every load, governed metric layer (28 metrics, one definition each) | `run_pipeline.py`, `pipeline/`, `sql/metric_views.sql` |
| People analytics | Workforce, attendance and leave, attrition (with a clearly labelled AI risk view), team productivity | dashboard pages 1-4 |
| Finance and cost | Payroll cost (reconciled 18/18 months), budget vs actual and KPI targets, profit and loss, receivables and cash | pages 5-8 |
| Intelligence | Department impact view, AI signals (anomalies, forecast with backtest), executive scorecard | pages 9-11 |
| Self-service (Task 18) | KPI explorer: 9 metrics, company → department → team, 4 roles with sign-in, small groups and their complements hidden in the data | page 12, `sql/t18_explorer.sql` |
| Live product (Task 17) | Public dashboard reading a public release of aggregates only; settings in the host's secret store; daily refresh that attacks its own release before publishing | `pipeline/publish.py`, `.github/workflows/refresh_data.yml`, `docs/go_live.md` |
| Metrics API (Task 19) | 5 metrics with value, definition, source, lineage and freshness; OpenAPI docs; lineage diagrams checked against the warehouse | `api/main.py`, `docs/api.md`, `docs/lineage.md` |
| Reporting (Tasks 16, 20) | Monthly PDF + Excel pack for any month, scheduled; 10-slide board pack rebuilt from the metric views | `build_report.py`, `board/build_board_pack.py` |
| Proof | 11 test suites, live-data checks against the answer keys, clean-machine runs on Linux, macOS and GitHub Actions | `tests/`, `docs/live_data_checks.md`, `docs/clean_machine_test.md` |

### What is not included
* Individual (salary-level) data on the live site or the API: only aggregates are published, by design.
* Write access of any kind: the dashboard and API are read-only.
* Real single sign-on: the four demo users sign in with passwords whose hashes live in the secret store.
* E-mailed report packs (the pack is a GitHub Actions download).
* A forecast accuracy number: every forecast month is after the data cut-off, so error cannot be measured yet.

### Known limits
* **Free hosting sleeps.** The dashboard after 12 quiet hours, the API after 15 minutes; the first visit after that
  takes about a minute. A small paid plan would remove this (docs/go_live.md).
* **Data cut-off 30 Sep 2026.** The source files are a fixed training extract; the daily refresh rebuilds and
  re-checks them but there is no new data feed.
* **Legal & Compliance is not shown on its own** on the live site, so Executive Office (1 person) cannot be worked out
  by subtraction. Both are inside every company total; the internal warehouse and the monthly pack show Legal.
* **Answer-key reconciliation runs locally only** (the course keys stay in the local vault); its result is published
  in `docs/live_data_checks.md`.
* **Teams** come from a sample task-board feed; one person = one delivery team.
* **The attrition model** is a baseline from one scoring date and cannot yet be validated against real exits; the
  board pack recommends not acting on it yet.
* Privacy covers subtraction within a month and level; differencing across months is not modelled (all groups shown
  are at or above the minimum size).

### Changed since 1.0.0-rc1
* Added: public release (`pipeline/publish.py`), data-source switch (`pipeline/datasource.py`), scheduled data
  refresh, landing page with headline numbers, grouped menu, freshness statement on every page.
* Added: KPI explorer with roles and sign-in, privacy break-it tests (15 attacks) and role tests (19 checks).
* Added: Metrics API, lineage module and diagrams, API tests (37 checks), Render blueprint.
* Added: board pack builder, live-data checks, these release notes.
* **Fixed (privacy):** company total minus the other departments revealed Executive Office's single salary
  (₹5,05,238 in Sep 2026); job levels, location tiers, work modes and attrition-risk groups had the same leak.
  Fixed with complementary suppression in the public release (docs/privacy_break_it.md).
* Fixed: published files are byte-stable (floats rounded, -0.0 normalised), so the refresh never commits noise.
* Changed: reconciliation sections on the live site explain that the answer keys stay local.
* Fixed (data): cost per head / cost per employee could flip by ₹0.01 between runs when the true value ended in exactly
  half a paisa (DuckDB adds in parallel, so the unrounded total varied in its last binary digit). The total is now
  rounded to the paisa before dividing (M10, t09, t13, explorer), so every rebuild gives the same release. Found by the
  Task 20 live-data check.
* Fixed (tests): two Phase 2/3 checks compared money as exact floats and failed about 1 run in 4 (DuckDB adds in
  parallel, so the last binary digit varies); they now compare to the paisa. 15 repeated runs pass.

## [1.0.0-rc1] - release candidate
* Added: monthly report pack (PDF + Excel) for any month, data cut-off from the data, scheduled on GitHub Actions,
  tests on every pull request, pinned versions (`requirements.txt`, `requirements-lock.txt`), Python 3.12.
* Fixed: a new department was silently dropped by the data contracts; unbudgeted payroll vanished from budget vs
  actual; deprecated Streamlit argument replaced on every page; GitHub runner pinned to ubuntu-24.04.
* Details: docs/release_notes_v1.0.0-rc1.md.

## [phase-3], [phase-2], [phase-1]
Phase tags mark the end of each course phase; see the README for what each phase delivered.
