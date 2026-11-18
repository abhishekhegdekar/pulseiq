"""Task 19 (PQ-19) - PulseIQ Metrics API: 5 governed metrics with their definition, source, lineage and freshness.

    uvicorn api.main:app --reload            # local: http://127.0.0.1:8000/docs
    curl http://127.0.0.1:8000/metrics/M09   # one metric, latest complete month

Reads ONLY the governed metric views (metrics.*), from the local warehouse or the public release in data/published
(pipeline/datasource.py: PULSEIQ_DATA_SOURCE = auto | warehouse | published). Read-only, no login needed: everything
it serves is a company or department aggregate that the public dashboard already shows, with small groups hidden.

Endpoints
  GET /                         what this service is, the 5 metrics, links
  GET /health                   is it up, and how fresh is the data
  GET /freshness                data cut-off, load and publish times, every feed's last date, refresh schedule
  GET /metrics                  the 5 metrics with definitions
  GET /metrics/{id}             value for a month (default: latest complete month), company or one department
  GET /metrics/{id}/history     one value per month for a period
Every metric response carries: value, unit, period, definition, formula, owner, source (view + raw files),
lineage (raw -> ETL -> warehouse -> checks -> view -> consumers) and freshness.
"""
import re
from datetime import date
from functools import lru_cache
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

from pipeline import datasource, lineage

API_VERSION = "1.0.0"
REFRESH_SCHEDULE = "Daily at 06:15 India time (00:45 UTC); a new release is published only when the data changes."

# metric id -> how to read it from the governed views. company_sql / dept_sql return (month, value [, dept cols]).
METRICS = {
    "M01": dict(unit="people", decimals=0, company_view="metrics.m01_headcount_company", dept_view="metrics.m01_headcount",
                company="SELECT month, headcount AS value FROM metrics.m01_headcount_company",
                dept="SELECT month, department_id, department_name, headcount AS value, group_size FROM metrics.m01_headcount"),
    "M05": dict(unit="percent", decimals=2, company_view="metrics.m05_attrition_rate_rolling_12m_company",
                dept_view="metrics.m05_attrition_rate_rolling_12m",
                company="SELECT month, attrition_rate_12m_pct AS value FROM metrics.m05_attrition_rate_rolling_12m_company",
                dept="""SELECT month, department_id, department_name, attrition_rate_12m_pct AS value, group_size
                        FROM metrics.m05_attrition_rate_rolling_12m"""),
    "M09": dict(unit="INR", decimals=2, company_view="metrics.m09_payroll_cost_company", dept_view="metrics.m09_payroll_cost",
                company="SELECT month, employer_cost AS value FROM metrics.m09_payroll_cost_company",
                dept="SELECT month, department_id, department_name, employer_cost AS value, group_size FROM metrics.m09_payroll_cost"),
    "M16": dict(unit="INR", decimals=2, company_view="metrics.m16_revenue", dept_view=None,
                company="SELECT month, revenue AS value FROM metrics.m16_revenue", dept=None),
    "M20": dict(unit="days", decimals=1, company_view="metrics.m20_dso", dept_view=None,
                company="SELECT month, dso_days AS value FROM metrics.m20_dso", dept=None),
}

app = FastAPI(
    title="PulseIQ Metrics API",
    version=API_VERSION,
    description="Five governed company metrics for Zenith Nova Technologies (fictional training data), each with its "
                "definition, source, lineage and data freshness. Read-only. Small groups are never returned.",
)


@lru_cache(maxsize=1)
def _con():
    return datasource.connect()


def q(sql: str, params: tuple = ()) -> pd.DataFrame:
    cur = _con().cursor()
    try:
        return datasource.read(cur, sql, params)
    finally:
        cur.close()


@lru_cache(maxsize=1)
def dictionary() -> dict:
    """Definitions from the official metric_dictionary, via the governed catalog view."""
    cat = q("SELECT * FROM metrics.metric_catalog")
    cols = {c.lower(): c for c in cat.columns}
    out = {}
    for _, r in cat.iterrows():
        d = {k: r[cols[k]] for k in cols if pd.notna(r[cols[k]])}
        out[d["metric_id"]] = d
    return out


def freshness_info() -> dict:
    s = q("SELECT * FROM metrics.t16_report_stamp").iloc[0]
    feeds = q("SELECT feed, source_table, last_date, sets_cutoff FROM metrics.t16_feed_freshness ORDER BY sort_order")
    man = datasource.manifest()
    cutoff = pd.Timestamp(s.cutoff_date).date()
    published = man.get("published_at_utc") if datasource.source() == "published" else None
    statement = (f"Data is complete up to {cutoff:%d %b %Y}: every monthly feed (payroll, headcount, attendance, "
                 f"closed ledger periods) has data to this date and nothing later is included. Loaded "
                 f"{pd.Timestamp(s.loaded_at):%d %b %Y %H:%M} UTC" + (f", published {published}" if published else "")
                 + f". {REFRESH_SCHEDULE}")
    return {
        "data_cutoff": str(cutoff),
        "latest_complete_month": str(pd.Timestamp(s.last_report_month).date())[:7],
        "loaded_at_utc": str(pd.Timestamp(s.loaded_at)),
        "published_at_utc": published,
        "source": datasource.source(),
        "quality_checks": {"run": int(s.checks_run), "passed": int(s.checks_passed),
                           "blocking_failures": int(s.blocking_failures)},
        "feeds": [{"feed": f.feed, "table": f.source_table, "last_date": str(pd.Timestamp(f.last_date).date()),
                   "sets_cutoff": bool(f.sets_cutoff)} for f in feeds.itertuples()],
        "refresh_schedule": REFRESH_SCHEDULE,
        "statement": statement,
    }


def describe(mid: str) -> dict:
    d = dictionary().get(mid, {})
    l = lineage.LINEAGE[mid]
    return {
        "metric_id": mid,
        "name": d.get("metric_name", l["name"]),
        "definition": d.get("business_definition"),
        "formula": d.get("formula"),
        "unit": METRICS[mid]["unit"],
        "good_direction": d.get("good_direction"),
        "owner": d.get("owner") or d.get("owner_team"),
        "caveat": d.get("caveat"),
        "minimum_group_size": int(d["min_group_size"]) if d.get("min_group_size") not in (None, "") else None,
        "breakdowns": ["company"] + (["department"] if METRICS[mid]["dept"] else []),
    }


def parse_month(month: Optional[str]) -> Optional[date]:
    if month is None:
        return None
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(422, "month must look like 2026-03")
    return date.fromisoformat(month + "-01")


def series(mid: str, department: Optional[str]) -> pd.DataFrame:
    m = METRICS[mid]
    if department is None:
        df = q(m["company"])
    else:
        if not m["dept"]:
            raise HTTPException(400, f"{mid} is a company-level metric; it has no department breakdown")
        if not re.fullmatch(r"D\d{2}", department):
            raise HTTPException(422, "department must look like D03")
        df = q(f"SELECT * FROM ({m['dept']}) WHERE department_id = ?", (department,))
    df["month"] = pd.to_datetime(df["month"]).dt.date
    return df.sort_values("month")


def known(mid: str) -> str:
    mid = mid.upper()
    if mid not in METRICS:
        raise HTTPException(404, f"Unknown metric '{mid}'. Available: {', '.join(METRICS)}")
    return mid


def rnd(v, d):
    return None if v is None or pd.isna(v) else (int(round(v)) if d == 0 else round(float(v), d))


@app.get("/", include_in_schema=False)
def root():
    return {"service": "PulseIQ Metrics API", "version": API_VERSION, "docs": "/docs",
            "metrics": [f"/metrics/{m}" for m in METRICS], "freshness": "/freshness",
            "data": "Zenith Nova Technologies - fictional training data"}


@app.get("/health", summary="Is the API up, and how fresh is its data")
def health():
    f = freshness_info()
    return {"status": "ok", "data_cutoff": f["data_cutoff"], "source": f["source"], "version": API_VERSION}


@app.get("/freshness", summary="Data freshness statement")
def freshness():
    return freshness_info()


@app.get("/metrics", summary="The 5 metrics this API serves, with definitions")
def list_metrics():
    return {"metrics": [describe(m) for m in METRICS], "freshness": freshness_info()["statement"]}


@app.get("/metrics/{metric_id}", summary="One metric for one month: value, definition, source, lineage, freshness")
def metric(metric_id: str,
           month: Optional[str] = Query(None, description="YYYY-MM. Default: the latest complete month"),
           department: Optional[str] = Query(None, description="Department id, e.g. D03. Default: whole company")):
    mid = known(metric_id)
    f = freshness_info()
    want = parse_month(month) or date.fromisoformat(f["latest_complete_month"] + "-01")
    if want > date.fromisoformat(f["data_cutoff"]):
        raise HTTPException(404, f"{want:%Y-%m} is after the data cut-off ({f['data_cutoff']})")
    df = series(mid, department)
    row = df[df.month == want]
    if row.empty:
        reason = ("not shown: the department is hidden to protect privacy (fewer people than the minimum group size, "
                  "or it protects such a group)" if department else "no value for this month")
        raise HTTPException(404, f"{mid} {want:%Y-%m}{' ' + department if department else ''}: {reason}")
    r = row.iloc[0]
    return {
        **describe(mid),
        "period": f"{want:%Y-%m}",
        "scope": {"level": "department", "department_id": department, "department_name": r.department_name}
                 if department else {"level": "company"},
        "value": rnd(r.value, METRICS[mid]["decimals"]),
        "source": {"view": METRICS[mid]["dept_view" if department else "company_view"],
                   "raw_files": [f"03_Data/csv/{t}.csv" for t in lineage.LINEAGE[mid]["raw"]]},
        "lineage": lineage.for_api(mid),
        "last_refresh": {"data_cutoff": f["data_cutoff"], "loaded_at_utc": f["loaded_at_utc"],
                         "published_at_utc": f["published_at_utc"]},
        "freshness": f["statement"],
    }


@app.get("/metrics/{metric_id}/history", summary="One value per month for a period")
def history(metric_id: str,
            start: Optional[str] = Query(None, alias="from", description="YYYY-MM, default 12 months before 'to'"),
            end: Optional[str] = Query(None, alias="to", description="YYYY-MM, default the latest complete month"),
            department: Optional[str] = Query(None, description="Department id, e.g. D03")):
    mid = known(metric_id)
    f = freshness_info()
    hi = parse_month(end) or date.fromisoformat(f["latest_complete_month"] + "-01")
    lo = parse_month(start) or (pd.Timestamp(hi) - pd.DateOffset(months=11)).date()
    if lo > hi:
        raise HTTPException(422, "'from' must not be after 'to'")
    df = series(mid, department)
    df = df[(df.month >= lo) & (df.month <= hi)]
    return {
        **describe(mid),
        "scope": {"level": "department", "department_id": department} if department else {"level": "company"},
        "from": f"{lo:%Y-%m}", "to": f"{hi:%Y-%m}",
        "values": [{"period": f"{m:%Y-%m}", "value": rnd(v, METRICS[mid]["decimals"])} for m, v in zip(df.month, df.value)],
        "note": "Months missing from a department series are hidden for privacy (small group) or have no data.",
        "lineage": lineage.for_api(mid),
        "freshness": f["statement"],
    }

