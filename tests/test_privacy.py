"""Task 18 - Try to break privacy on purpose. Every check is an attack someone could really try on the PUBLIC
release (data/published/*.parquet = exactly what the live site and the API serve). The internal warehouse is used only
as the ground truth to know which groups really exist.

Run after python run_pipeline.py and python -m pipeline.publish:   python -m tests.test_privacy
The findings and fixes are written up in docs/privacy_break_it.md.
"""
import re
import sys

import duckdb
import pandas as pd

from pipeline import datasource
from pipeline.config import CSV_DIR, DB_PATH, PUBLISHED_DIR
from pipeline.publish import NEVER_PUBLISH

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))


pub = datasource.connect("published")
wh = duckdb.connect(str(DB_PATH), read_only=True) if DB_PATH.exists() else None
objects = [r[0] + "." + r[1] for r in pub.execute(
    "SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema IN ('metrics','dq')").fetchall()]
ex = pub.execute("SELECT * FROM metrics.t18_explorer").df()

# ------------------------------------------------------------------ the explorer
shown, hidden = ex[ex.status.isin(["Shown", "No data"])], ex[ex.status.str.startswith("Hidden")]
bad = shown[(shown.level != "Company") & (shown.group_size < shown.min_group_size)]
check("Explorer: no shown group is under its minimum size", bad.empty, bad.head(3).to_dict("records"))
check("Explorer: hidden rows carry no value and no group size", hidden.value.isna().all() and hidden.group_size.isna().all())

ex["parent"] = ex.apply(lambda r: "ALL" if r.level == "Department" else r.department_id, axis=1)
kids = ex[ex.level != "Company"]
counts = kids.assign(h=kids.status.str.startswith("Hidden")).groupby(["metric_id", "month", "level", "parent"]).h.sum()
parent_hidden = ex[(ex.level == "Department") & ex.status.str.startswith("Hidden")][["metric_id", "month", "department_id"]]
ones = counts[counts == 1].reset_index()
ones = ones[~ones.set_index(["metric_id", "month", "parent"]).index.isin(
    parent_hidden.set_index(["metric_id", "month", "department_id"]).index)]
check("Explorer: never exactly ONE hidden group under a visible total (subtraction attack)", ones.empty,
      ones.head(3).to_dict("records"))
t = ex[ex.level == "Team"].merge(parent_hidden.assign(ph=True), on=["metric_id", "month", "department_id"], how="left")
check("Explorer: every team of a hidden department is hidden", t[t.ph.notna()].value.isna().all())

if wh is not None:
    truth = wh.execute("SELECT * FROM clean.t18_long WHERE level > 0 AND group_size BETWEEN 1 AND 2").df()
    m = truth.merge(ex.assign(level_order=ex.level.map({"Department": 1, "Team": 2})),
                    left_on=["metric_id", "month", "level", "department_id", "team_key"],
                    right_on=["metric_id", "month", "level_order", "department_id", "team_key"], how="left")
    check(f"Explorer: all {len(truth)} real groups of 1 or 2 people are hidden", m.value_y.isna().all(),
          m[m.value_y.notna()].head(3).to_dict("records"))

# ------------------------------------------------------------------ every published department view
depts = set(ex[ex.level == "Department"].department_name)
leaks = []
for obj in objects:
    df = pub.execute(f"SELECT * FROM {obj}").df()
    col = "department_name" if "department_name" in df.columns else None
    if col is None and {"group_type", "group_value"} <= set(df.columns):
        df = df[df.group_type == "Department"].rename(columns={"group_value": "department_name"})
        col = "department_name" if len(df) else None
    period = next((c for c in ["month", "as_of_date", "report_date"] if c in df.columns), None)
    if col is None or obj == "metrics.t18_explorer" or "team_name" in df.columns:
        continue
    extra = [c for c in ["city_tier", "work_mode", "leave_group", "kpi", "field"] if c in df.columns]
    keys = ([period] if period else []) + extra
    for k, g in (df.groupby(keys) if keys else [((), df)]):
        missing = depts - set(g[col])
        if len(missing) == 1 and not extra:
            leaks.append((obj, k, missing))
check("Every department view: never exactly one department missing in a period", not leaks, leaks[:3])

# ------------------------------------------------------------------ breakdowns inside a department or the company
if wh is not None:
    specs = [("metrics.m01_headcount_by_location_tier", "city_tier",
              "SELECT month, department_id, city_tier AS c FROM clean.employee_month_end GROUP BY ALL", ["month", "department_id"]),
             ("metrics.m01_headcount_by_work_mode", "work_mode",
              "SELECT month, department_id, work_mode AS c FROM clean.employee_month_end GROUP BY ALL", ["month", "department_id"]),
             ("metrics.t09_payroll_level_month", "job_level",
              """SELECT date_trunc('month', p.period_end_date)::DATE AS month, 'L' || r.level AS c
                 FROM clean.fact_payroll p JOIN wh.dim_role r USING (role_id) GROUP BY ALL""", ["month"])]
    for obj, col, uni_sql, keys in specs:
        df = pub.execute(f"SELECT * FROM {obj}").df()
        uni = wh.execute(uni_sql).df()
        df["month"], uni["month"] = pd.to_datetime(df.month), pd.to_datetime(uni.month)
        shown_sets = df.groupby(keys)[col].apply(set)
        bad = []
        for k, cats in uni.groupby(keys).c.apply(set).items():
            if k in shown_sets.index:
                hidden_n = len(cats - shown_sets[k])
                if hidden_n == 1:
                    bad.append((k, cats - shown_sets[k]))
        check(f"{obj.split('.')[1]}: never exactly one hidden {col} under a shown total", not bad, bad[:3])

    risk = pub.execute("SELECT * FROM metrics.t07_risk_by_group").df()
    tr = wh.execute("""SELECT 'Job level' AS group_type, 'Level ' || job_level AS v FROM clean.t07_risk
                       UNION ALL SELECT 'Tenure', tenure_band FROM clean.t07_risk
                       UNION ALL SELECT 'Work mode', work_mode FROM clean.t07_risk""").df().drop_duplicates()
    bad = [gt for gt, g in tr.groupby("group_type") if len(set(g.v) - set(risk[risk.group_type == gt].group_value)) == 1]
    check("Attrition-risk groups: never exactly one hidden group per type", not bad, bad)

# ------------------------------------------------------------------ the release itself
check("Release holds only metrics.* and dq.* objects", all(o.split(".")[0] in ("metrics", "dq") for o in objects))
check("Release holds none of the never-publish tables (record ids, answer keys)", not (set(objects) & NEVER_PUBLISH),
      set(objects) & NEVER_PUBLISH)
names = set(pd.read_csv(CSV_DIR / "dim_employee.csv", usecols=["full_name"]).full_name.dropna())
found = []
for f in sorted(PUBLISHED_DIR.glob("*.parquet")):
    d = pd.read_parquet(f)
    for c in d.select_dtypes(include=["object", "string"]).columns:
        vals = set(d[c].dropna().astype(str))
        if any(re.search(r"EMP-\d{3,}", v) for v in vals) or vals & names:
            found.append(f"{f.name}:{c}")
check("No employee id or employee name anywhere in the release", not found, found[:5])
small = []
for obj in objects:
    d = pub.execute(f"SELECT * FROM {obj}").df()
    if {"group_size", "min_group_size"} <= set(d.columns) and obj != "metrics.t18_explorer":
        s = d[(d.group_size.notna()) & (d.group_size < d.min_group_size)]
        if len(s):
            small.append((obj, len(s)))
check("Every published view with a group size respects its minimum", not small, small)
size = sum(f.stat().st_size for f in PUBLISHED_DIR.glob("*.parquet"))
check(f"Release size {size / 1024:,.0f} KB is far under the 200 MB host limit", size < 50 * 1024 * 1024)

if __name__ == "__main__":
    for name, ok, detail in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   -> {detail}"))
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed} of {len(results)} privacy attacks failed to find a leak.")
    sys.exit(0 if passed == len(results) else 1)
