"""Task 19 (PQ-19) - Data lineage for the 5 metrics the API exposes: raw file -> ETL -> warehouse -> quality checks ->
clean layer -> metric view -> dashboard, report and API.

This file is the ONE place lineage is written. It feeds:
  * the API (every response carries its metric's lineage)            api/main.py
  * the lineage document with Mermaid diagrams                       python -m pipeline.lineage  -> docs/lineage.md
  * a check that every table, column, view and page named here exists   python -m tests.test_api (lineage part)
So the diagram cannot quietly go out of date: rename a view or a column and the check fails.
"""
from pathlib import Path

from pipeline.config import ROOT

DQ = {
    "DQ-C01": "Payroll equals ledger (ALERT: reported, rows kept)",
    "DQ-C02": "Ledger balanced (BLOCK: load stops)",
    "DQ-C03": "Unique payroll rows (EXCLUDE_ROWS: 2 duplicates left out)",
    "DQ-C04": "No orphan employees (EXCLUDE_ROWS: 2 payroll rows left out)",
    "DQ-C13": "Pipeline freshness (BLOCK)",
    "DQ-C14": "Minimum group size (BLOCK: no small group may reach a metric view)",
}

LINEAGE = {
    "M01": {
        "name": "Headcount",
        "raw": {"fact_headcount_monthly": ["month_start_date", "department_id", "headcount_start", "headcount_end"],
                "dim_department": ["department_id", "department_name"]},
        "dq": ["DQ-C13", "DQ-C14"],
        "clean": [],
        "views": ["metrics.m01_headcount", "metrics.m01_headcount_company"],
        "consumers": {"Dashboard": ["views/home.py", "pages/1_Workforce_and_Headcount.py", "pages/12_KPI_Explorer.py"],
                      "Monthly pack": ["build_report.py (section 2)"],
                      "API": ["/metrics/M01"]},
    },
    "M05": {
        "name": "Attrition rate, rolling 12 months",
        "raw": {"fact_headcount_monthly": ["month_start_date", "department_id", "exits", "headcount_end"],
                "dim_department": ["department_id", "department_name"]},
        "dq": ["DQ-C13", "DQ-C14"],
        "clean": [],
        "views": ["metrics.m05_attrition_rate_rolling_12m", "metrics.m05_attrition_rate_rolling_12m_company"],
        "consumers": {"Dashboard": ["views/home.py", "pages/3_Attrition.py", "pages/12_KPI_Explorer.py"],
                      "Monthly pack": ["build_report.py (section 2)"],
                      "API": ["/metrics/M05"]},
    },
    "M09": {
        "name": "Payroll cost (employer cost)",
        "raw": {"fact_payroll": ["payroll_item_id", "run_id", "employee_id", "employee_key", "period_end_date",
                                 "employer_cost"],
                "dim_employee": ["employee_key", "employee_id", "department_id"],
                "dim_department": ["department_id", "department_name"]},
        "dq": ["DQ-C03", "DQ-C04", "DQ-C01", "DQ-C14"],
        "clean": ["clean.fact_payroll", "clean.payroll_dept_month", "clean.t09_payroll_dept_month"],
        "views": ["metrics.m09_payroll_cost", "metrics.m09_payroll_cost_company", "metrics.t09_payroll_company_month",
                  "metrics.t10_budget_vs_actual_company", "metrics.t15_scorecard"],
        "consumers": {"Dashboard": ["views/home.py", "pages/5_Payroll_Cost.py", "pages/6_Budget_and_KPIs.py",
                                    "pages/11_Executive_Scorecard.py", "pages/12_KPI_Explorer.py"],
                      "Monthly pack": ["build_report.py (sections 1 and 3)"],
                      "API": ["/metrics/M09"]},
    },
    "M16": {
        "name": "Revenue",
        "raw": {"fact_ledger": ["posting_period", "account_code", "signed_amount_debit_positive"]},
        "dq": ["DQ-C02", "DQ-C13"],
        "clean": ["clean.ledger_month"],
        "views": ["metrics.m16_revenue", "metrics.t11_pnl_month", "metrics.t15_scorecard"],
        "consumers": {"Dashboard": ["views/home.py", "pages/7_Profit_and_Loss.py", "pages/11_Executive_Scorecard.py"],
                      "Monthly pack": ["build_report.py (sections 1 and 4)"],
                      "API": ["/metrics/M16"]},
    },
    "M20": {
        "name": "Days sales outstanding (DSO)",
        "raw": {"fact_ledger": ["entry_date", "account_code", "source_type", "debit", "signed_amount_debit_positive"],
                "dim_date": ["month_start_date", "month_end_date"]},
        "dq": ["DQ-C02", "DQ-C13"],
        "clean": [],
        "views": ["metrics.m20_dso", "metrics.t15_scorecard"],
        "consumers": {"Dashboard": ["pages/8_Receivables_and_Cash.py", "pages/11_Executive_Scorecard.py"],
                      "Monthly pack": ["build_report.py (sections 1 and 5)"],
                      "API": ["/metrics/M20"]},
    },
}

ETL = "pipeline/etl.py: contract check (type, empty, allowed values, format) -> staging.(same table name), failures -> quarantine.(same table name)"
WAREHOUSE = "pipeline/warehouse.py: primary keys, employee_key history, orphan check -> wh.(same table name)"


def for_api(metric_id: str) -> dict:
    """The lineage block every API response carries."""
    l = LINEAGE[metric_id]
    return {
        "raw_files": [f"03_Data/csv/{t}.csv ({', '.join(c)})" for t, c in l["raw"].items()],
        "etl": ETL,
        "warehouse_tables": [f"wh.{t}" for t in l["raw"]],
        "quality_checks": [f"{c} {DQ[c]}" for c in l["dq"]],
        "clean_layer": l["clean"],
        "metric_views": l["views"],
        "used_by": l["consumers"],
        "diagram": "docs/lineage.md#" + metric_id.lower(),
    }


def mermaid(metric_id: str) -> str:
    l = LINEAGE[metric_id]
    lines = ["flowchart LR"]
    for i, (t, cols) in enumerate(l["raw"].items()):
        lines.append(f'  R{i}["03_Data/csv/{t}.csv<br/>{", ".join(cols)}"] --> E{i}["ETL + contract<br/>staging.{t}"]')
        lines.append(f'  E{i} --> W{i}["wh.{t}"]')
    dq = "<br/>".join(l["dq"])
    lines.append(f'  Q{{"Quality checks<br/>{dq}"}}')
    for i in range(len(l["raw"])):
        lines.append(f"  W{i} --> Q")
    prev = "Q"
    for j, c in enumerate(l["clean"]):
        lines.append(f'  {prev} --> C{j}["{c}"]')
        prev = f"C{j}"
    for k, v in enumerate(l["views"]):
        lines.append(f'  {prev} --> V{k}["{v}"]')
    lines.append('  V0 --> D["Dashboard pages"]')
    lines.append('  V0 --> P["Monthly pack"]')
    lines.append(f'  V0 --> A["API /metrics/{metric_id}"]')
    lines.append("  classDef raw fill:#eef4fc,stroke:#2a78d6")
    lines.append("  classDef out fill:#fff4ee,stroke:#eb6834")
    lines.append("  class " + ",".join(f"R{i}" for i in range(len(l["raw"]))) + " raw")
    lines.append("  class D,P,A out")
    return "\n".join(lines)


def column_impact() -> dict:
    """raw table.column -> metrics that break if the column is renamed or removed."""
    out = {}
    for mid, l in LINEAGE.items():
        for t, cols in l["raw"].items():
            for c in cols:
                out.setdefault(f"{t}.{c}", []).append(mid)
    return dict(sorted(out.items()))


def check(con) -> list:
    """Problems found when the lineage is compared with the real warehouse and files ([] = lineage is true)."""
    problems = []
    for mid, l in LINEAGE.items():
        for t, cols in l["raw"].items():
            have = {r[0] for r in con.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = 'raw' AND table_name = ?", [t]).fetchall()}
            if not have:
                problems.append(f"{mid}: raw.{t} does not exist")
            problems += [f"{mid}: raw.{t}.{c} does not exist" for c in cols if have and c not in have]
            if not con.execute("SELECT 1 FROM information_schema.tables WHERE table_schema='wh' AND table_name=?", [t]).fetchone():
                problems.append(f"{mid}: wh.{t} does not exist")
        for obj in l["clean"] + l["views"]:
            s, n = obj.split(".")
            if not con.execute("SELECT 1 FROM information_schema.tables WHERE table_schema=? AND table_name=?", [s, n]).fetchone():
                problems.append(f"{mid}: {obj} does not exist")
        for f in l["consumers"]["Dashboard"]:
            if not (ROOT / f).exists():
                problems.append(f"{mid}: page {f} does not exist")
    return problems


def write_doc(path: Path = ROOT / "docs" / "lineage.md") -> Path:
    parts = ["# Data lineage: where every API number comes from (Task 19)", "",
             "Generated by `python -m pipeline.lineage` from `pipeline/lineage.py`, the same source the API uses. "
             "`tests/test_api.py` checks that every file, column, table, view and page below really exists.", "",
             "Every metric follows the same path: **raw CSV file → ETL with data contract (staging / quarantine) → "
             "star-schema warehouse (`wh`) → 14 quality checks (bad rows excluded or reported) → clean layer → "
             "governed metric view (`metrics`) → dashboard pages, monthly pack and API**. The live site and the API "
             "read the public release of the metric views (`data/published`, `python -m pipeline.publish`).", ""]
    parts += ["## Overview", "", "```mermaid", "flowchart LR",
              '  RAW["03_Data/csv<br/>29 raw files"] --> ETL["pipeline/etl.py<br/>contracts"] --> WH["wh.*<br/>star schema"]',
              '  WH --> DQ{"14 quality checks"} --> CL["clean.*"] --> MV["metrics.*<br/>governed views"]',
              '  MV --> PUB["data/published<br/>public release"]',
              '  PUB --> APP["Live dashboard"]', '  PUB --> API["Metrics API"]', '  MV --> PACK["Monthly pack"]', "```", ""]
    for mid, l in LINEAGE.items():
        parts += [f"## {mid}", "", f"**{l['name']}**", "", "```mermaid", mermaid(mid), "```", "",
                  "| Step | What |", "|---|---|"]
        parts += [f"| Raw file | `03_Data/csv/{t}.csv`: {', '.join(f'`{c}`' for c in cols)} |" for t, cols in l["raw"].items()]
        parts += [f"| ETL | {ETL} |", f"| Warehouse | {WAREHOUSE} |",
                  f"| Quality checks | {'; '.join(f'{c} {DQ[c]}' for c in l['dq'])} |",
                  f"| Clean layer | {', '.join(f'`{c}`' for c in l['clean']) or '(reads the warehouse directly)'} |",
                  f"| Metric views | {', '.join(f'`{v}`' for v in l['views'])} |"]
        parts += [f"| {k} | {', '.join(f'`{x}`' for x in v)} |" for k, v in l["consumers"].items()]
        parts += [""]
    parts += ["## Think for yourself: a column is renamed in the raw feed. Which metrics break?", "",
              "From the lineage above, column by column:", "", "| Raw column | Metrics that break |", "|---|---|"]
    parts += [f"| `{c}` | {', '.join(m)} |" for c, m in column_impact().items()]
    parts += ["", "**What actually happens:** a renamed column is a missing contract column, so `pipeline/etl.py` stops the "
              "load before anything reaches the warehouse (`tests/test_etl.py`: *missing contract column stops the load*). "
              "Nothing breaks silently: the live site keeps the last good release, the scheduled refresh fails and "
              "GitHub e-mails the owner. The worst columns are `fact_ledger.account_code` and "
              "`fact_ledger.signed_amount_debit_positive` (revenue, DSO and every P&L number) and "
              "`fact_headcount_monthly.department_id` (headcount, attrition and every department view).", ""]
    path.write_text("\n".join(parts))
    return path


if __name__ == "__main__":
    print(f"Wrote {write_doc()}")
