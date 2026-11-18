# PulseIQ Metrics API (Task 19)

A small read-only REST API that serves **5 governed company metrics**, each with its **value, definition, source,
lineage and last refresh**. Built with FastAPI (`api/main.py`), reading only the governed metric views, from the same
public release as the live dashboard (`data/published`).

| | |
|---|---|
| Live | `https://<your-render-service>.onrender.com` (set after deploy, see docs/go_live.md) |
| Local | `uvicorn api.main:app --reload` then `http://127.0.0.1:8000` |
| Interactive docs (OpenAPI) | `/docs` on either address |
| Login | none: the API only serves aggregates the public dashboard already shows, small groups hidden |
| Free-plan note | the live service sleeps after 15 minutes idle; the first call after that takes about a minute |

Set the address once, then copy the examples:
```bash
API=http://127.0.0.1:8000        # or the live address
```

## The 5 metrics

| Id | Metric | Unit | Breakdown | Why it is exposed |
|---|---|---|---|---|
| M01 | Headcount | people | company, department | size of the business, base of every people metric |
| M05 | Attrition rate, rolling 12 months | percent | company, department | are we keeping people |
| M09 | Payroll cost (employer cost) | INR | company, department | the largest cost, over 80% of expense |
| M16 | Revenue | INR | company | is the business growing |
| M20 | Days sales outstanding | days | company | is profit turning into cash |

## Endpoints

| Method and path | Returns |
|---|---|
| `GET /health` | status, data cut-off, data source |
| `GET /freshness` | the data freshness statement, cut-off, load and publish times, every feed's last date, refresh schedule |
| `GET /metrics` | the 5 metrics with definitions |
| `GET /metrics/{id}?month=YYYY-MM&department=Dnn` | one value + definition, formula, owner, source, lineage, last refresh |
| `GET /metrics/{id}/history?from=YYYY-MM&to=YYYY-MM&department=Dnn` | one value per month |

## Examples (real responses from the published data)

### Freshness statement
```bash
curl "$API/freshness"
```
Response `200` (trimmed):
```json
{
  "data_cutoff": "2026-09-30",
  "latest_complete_month": "2026-09",
  "loaded_at_utc": "2026-11-18 11:49:38.101790",
  "published_at_utc": "2026-11-18T11:57:03Z",
  "quality_checks": {
    "run": 14,
    "passed": 5,
    "blocking_failures": 0
  },
  "refresh_schedule": "Daily at 06:15 India time (00:45 UTC); a new release is published only when the data changes.",
  "statement": "Data is complete up to 30 Sep 2026: every monthly feed (payroll, headcount, attendance, closed ledger periods) has data to this date and nothing later is included. Loaded 18 Nov 2026 11:49 UTC, published 2026-11-18T11:57:03Z. Daily at 06:15 India time (00:45 UTC); a new release is published only when the data changes."
}
```

### Payroll cost, whole company, latest complete month
```bash
curl "$API/metrics/M09"
```
Response `200` (trimmed):
```json
{
  "metric_id": "M09",
  "name": "Payroll cost (employer cost)",
  "definition": "Full cost of employees to the company: gross pay plus employer PF and ESI.",
  "formula": "SUM(employer_cost)",
  "unit": "INR",
  "owner": "Finance",
  "caveat": "Must reconcile with ledger accounts 5001-5005",
  "minimum_group_size": 5,
  "period": "2026-09",
  "scope": {
    "level": "company"
  },
  "value": 55519621.87,
  "source": {
    "view": "metrics.m09_payroll_cost_company",
    "raw_files": [
      "03_Data/csv/fact_payroll.csv",
      "03_Data/csv/dim_employee.csv",
      "03_Data/csv/dim_department.csv"
    ]
  },
  "last_refresh": {
    "data_cutoff": "2026-09-30",
    "loaded_at_utc": "2026-11-18 11:49:38.101790",
    "published_at_utc": "2026-11-18T11:57:03Z"
  },
  "freshness": "Data is complete up to 30 Sep 2026: every monthly feed (payroll, headcount, attendance, closed ledger periods) has data to this date and nothing later is included. Loaded 18 Nov 2026 11:49 UTC, published 2026-11-18T11:57:03Z. Daily at 06:15 India time (00:45 UTC); a new release is published only when the data changes."
}
```

### Headcount for one department and month
```bash
curl "$API/metrics/M01?department=D03&month=2026-03"
```
Response `200` (trimmed):
```json
{
  "metric_id": "M01",
  "name": "Headcount",
  "period": "2026-03",
  "scope": {
    "level": "department",
    "department_id": "D03",
    "department_name": "Data & AI"
  },
  "value": 47,
  "source": {
    "view": "metrics.m01_headcount",
    "raw_files": [
      "03_Data/csv/fact_headcount_monthly.csv",
      "03_Data/csv/dim_department.csv"
    ]
  }
}
```

### Revenue, month by month
```bash
curl "$API/metrics/M16/history?from=2026-01&to=2026-06"
```
Response `200` (trimmed):
```json
{
  "metric_id": "M16",
  "name": "Revenue",
  "unit": "INR",
  "from": "2026-01",
  "to": "2026-06",
  "values": [
    {
      "period": "2026-01",
      "value": 62791500.0
    },
    {
      "period": "2026-02",
      "value": 64840700.0
    },
    {
      "period": "2026-03",
      "value": 74883800.0
    },
    {
      "...": "3 more"
    }
  ]
}
```

### Lineage block (part of every metric response)
```bash
curl "$API/metrics/M20"
```
Response `200` (trimmed):
```json
{
  "metric_id": "M20",
  "lineage": {
    "raw_files": [
      "03_Data/csv/fact_ledger.csv (entry_date, account_code, source_type, debit, signed_amount_debit_positive)",
      "03_Data/csv/dim_date.csv (month_start_date, month_end_date)"
    ],
    "etl": "pipeline/etl.py: contract check (type, empty, allowed values, format) -> staging.(same table name), failures -> quarantine.(same table name)",
    "warehouse_tables": [
      "wh.fact_ledger",
      "wh.dim_date"
    ],
    "quality_checks": [
      "DQ-C02 Ledger balanced (BLOCK: load stops)",
      "DQ-C13 Pipeline freshness (BLOCK)"
    ],
    "clean_layer": [],
    "metric_views": [
      "metrics.m20_dso",
      "metrics.t15_scorecard"
    ],
    "used_by": {
      "Dashboard": [
        "pages/8_Receivables_and_Cash.py",
        "pages/11_Executive_Scorecard.py"
      ],
      "Monthly pack": [
        "build_report.py (sections 1 and 5)"
      ],
      "API": [
        "/metrics/M20"
      ]
    },
    "diagram": "docs/lineage.md#m20"
  }
}
```

## Errors (also examples: the test checks these codes too)

| Call | Code | Why |
|---|---|---|
| `/metrics/M09?department=D00` | 404 | Executive Office is hidden to protect privacy (1 person) |
| `/metrics/M09?department=D10` | 404 | Legal & Compliance is hidden so Executive Office cannot be worked out by subtraction |
| `/metrics/M01?month=2026-12` | 404 | after the data cut-off |
| `/metrics/M20?department=D01` | 400 | DSO is a company-level metric |
| `/metrics/M99` | 404 | unknown metric |
| `/metrics/M01?month=26-3` | 422 | month must look like 2026-03 |

## Where every number comes from
Each response carries a `lineage` block; the full diagrams are in [docs/lineage.md](lineage.md).
`tests/test_api.py` checks that every endpoint returns a definition and a source, that every value equals the
governed view in the warehouse, that hidden departments are refused, that every example in this file still works,
and that the lineage names only tables, columns, views and pages that exist.
