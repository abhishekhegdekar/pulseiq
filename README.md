# PulseIQ

Workforce analytics and BI cockpit for **Zenith Nova Technologies** (fictional client, part of Aura Workforce).
PulseIQ loads people, payroll, finance and team data into a validated star-schema warehouse, guards it with
automatic quality checks, defines every company metric once, and shows it on a Streamlit dashboard.

## Phase 1 status (tag `phase-1`)
| Task | What it does | Proof |
|---|---|---|
| 1 ETL + data contracts | 29 files → `raw` → `staging` / `quarantine`, count summary | `python -m pipeline.etl`, `python -m tests.test_etl` |
| 2 Star-schema warehouse | `wh.*` with primary keys, SCD-2 joins via `employee_key` | `python -m pipeline.warehouse`, [docs/star_schema.md](docs/star_schema.md) |
| 3 Data quality gatekeeper | 14 checks, `dq.dq_results`, each check proven with a planted row | `python -m pipeline.dq_checks`, `python -m tests.test_dq_checks` |
| 4 Governed metric layer | 28 metric views + `metrics.metric_catalog`, small groups hidden | `python -m pipeline.metrics`, `python -m tests.hand_checks` |
| 5 Workforce dashboard | KPI cards, trend, departments, location tier, work mode, filters | `streamlit run app.py` |

## Tech stack
Python 3.11+ · DuckDB · pandas · Streamlit · Plotly · Git/GitHub

## Run it locally
1. `python3 -m venv .venv && source .venv/bin/activate`
2. `pip install -r 05_Starter/requirements.txt`
3. `python run_pipeline.py` (ETL → warehouse → metrics → quality checks, about 10 seconds)
4. `streamlit run app.py` and open http://localhost:8501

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
app.py + pages/  (Streamlit reads ONLY metrics.* and dq.*)
```

## Folder map
| Path | Contents |
|---|---|
| `pipeline/` | contracts, ETL, warehouse, quality checks, metric builder |
| `sql/metric_views.sql` | every metric definition |
| `tests/` | ETL tests, "testing the tests" for all 14 checks, 5 hand checks |
| `app.py`, `pages/`, `views/`, `dashboard/` | the web app |
| `docs/` | ER diagram, contract notes, decisions, quality notes, hand checks, CEO questions |
| `03_Data/`, `05_Starter/` | kit data and starter files (unchanged) |

## How I verified it works
* Every table: rows in = passed + quarantined (29/29); pipeline re-runs without doubling anything.
* 38 key relationships checked, 0 unexplained orphans; warehouse row counts equal Task 1 output.
* 14/14 quality checks proved they fail on a planted bad row; 11/11 planted issues in the dataset found.
* 28/28 metric views return data; 5 metrics re-calculated by hand; company payroll matches the reconciliation key for all 18 months.

## Limitations and next steps
* Forecast accuracy (M28) waits for actuals after Sep 2026.
* The calendar dimension ends in Dec 2026; forecasts for 2027 join on `forecast_month`.
* Phase 2: attendance, attrition, team and payroll-cost dashboards.
