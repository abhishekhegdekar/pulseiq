"""Task 17 (PQ-17) - Publish the PUBLIC release of the data: governed aggregates only, as small Parquet files.

    python -m pipeline.publish            # after python run_pipeline.py

The live dashboard, the API and the scheduled refresh read these files from the repository (data/published/), never
the warehouse. What goes out and what stays in:

  PUBLISHED   every metrics.* view (aggregates, small groups already hidden) and the latest quality-check summary
  NEVER       raw, staging, warehouse (wh), clean and quarantine tables: they hold one row per person, per payslip,
              per invoice. dq.dq_exceptions (ids of bad records). Anything built from the course answer keys
              (04_Validation_Vault stays local by its own rule).

DISCLOSURE CONTROL - the second privacy rule (Task 18 break-it test)
  Hiding a small group is not enough when the total is shown too: Executive Office has 1 person, so
  "company payroll - all other departments" WAS that person's pay. Before writing, this script hides one more group
  wherever exactly one group is hidden under a published total ("complementary suppression"):
    * departments: the department the explorer hides as the complement (metrics.t18_explorer, today Legal &
      Compliance) is left out of every department-level view, so both views always agree
    * department x location tier, department x work mode, job level, attrition-risk groups: per period and parent,
      if exactly one group is hidden, the smallest visible group (by average size, so always the same one) is
      left out too
  tests/test_privacy.py attacks the published files and fails if any single hidden group can still be worked out.

Writes data/published/<schema>__<name>.parquet and manifest.json. Files whose content did not change are left
untouched (timestamps such as run_at are ignored), so the scheduled refresh only commits real changes.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone

import duckdb
import pandas as pd

from pipeline.config import DB_PATH, PUBLISHED_DIR

NEVER_PUBLISH = {
    "dq.dq_exceptions",                 # record ids of bad rows
    "dq.dq_results",                    # full check history; dq.v_dq_latest is the summary the app uses
    # built from the course answer keys (04_Validation_Vault): the keys stay local
    "dq.payroll_reconciliation", "dq.payroll_excluded_rows", "dq.payroll_exclusion_effect",
    "dq.finance_tieout", "dq.dept_reference_summary", "dq.dept_reference_differences",
}
DROP_COLUMNS = {"dq.v_dq_latest": ["example"]}           # examples can hold employee ids
VOLATILE = {"run_at", "loaded_at", "load_run_id", "started_at", "finished_at"}   # ignored when comparing content

# Group views that break a published total down further: (view, period cols, parent cols, child col, size col,
# universe SQL = the same groups BEFORE the minimum-size filter, read from the internal warehouse)
GROUP_VIEWS = [
    ("metrics.m01_headcount_by_location_tier", ["month"], ["department_id"], "city_tier", "headcount",
     "SELECT month, department_id, city_tier, COUNT(DISTINCT employee_id) AS n FROM clean.employee_month_end GROUP BY ALL"),
    ("metrics.m01_headcount_by_work_mode", ["month"], ["department_id"], "work_mode", "headcount",
     "SELECT month, department_id, work_mode, COUNT(DISTINCT employee_id) AS n FROM clean.employee_month_end GROUP BY ALL"),
    ("metrics.m01_headcount_by_location_tier_company", ["month"], [], "city_tier", "headcount",
     "SELECT month, city_tier, COUNT(DISTINCT employee_id) AS n FROM clean.employee_month_end GROUP BY ALL"),
    ("metrics.m01_headcount_by_work_mode_company", ["month"], [], "work_mode", "headcount",
     "SELECT month, work_mode, COUNT(DISTINCT employee_id) AS n FROM clean.employee_month_end GROUP BY ALL"),
    ("metrics.t09_payroll_level_month", ["month"], [], "job_level", "employees_paid",
     """SELECT date_trunc('month', p.period_end_date)::DATE AS month, 'L' || r.level AS job_level,
               COUNT(DISTINCT p.employee_id) AS n
        FROM clean.fact_payroll p JOIN wh.dim_role r USING (role_id) GROUP BY ALL"""),
    ("metrics.t07_risk_by_group", ["as_of_date"], ["group_type"], "group_value", "employees_scored",
     """SELECT as_of_date, 'Department' AS group_type, d.department_name AS group_value, COUNT(*) AS n
        FROM clean.t07_risk r JOIN wh.dim_department d USING (department_id) GROUP BY ALL
        UNION ALL SELECT as_of_date, 'Job level', 'Level ' || job_level, COUNT(*) FROM clean.t07_risk GROUP BY ALL
        UNION ALL SELECT as_of_date, 'Tenure', tenure_band, COUNT(*) FROM clean.t07_risk GROUP BY ALL
        UNION ALL SELECT as_of_date, 'Work mode', work_mode, COUNT(*) FROM clean.t07_risk GROUP BY ALL"""),
]


def published_objects(con) -> list:
    rows = con.execute("""SELECT table_schema || '.' || table_name FROM information_schema.tables
                          WHERE table_schema IN ('metrics', 'dq') ORDER BY 1""").fetchall()
    return [r[0] for r in rows if r[0] not in NEVER_PUBLISH]


def complement_departments(con) -> pd.DataFrame:
    """Departments the explorer hides only to protect another hidden department (one rule for the whole release)."""
    return con.execute("""SELECT DISTINCT department_id, department_name FROM metrics.t18_explorer
                          WHERE level = 'Department' AND status = 'Hidden: protects a smaller hidden group'""").df()


def drop_departments(df: pd.DataFrame, depts: pd.DataFrame) -> pd.DataFrame:
    ids, names = set(depts.department_id), set(depts.department_name)
    keep = pd.Series(True, index=df.index)
    if "department_id" in df.columns:
        keep &= ~df["department_id"].isin(ids)
    if "department_name" in df.columns:
        keep &= ~df["department_name"].isin(names)
    if {"group_type", "group_value"} <= set(df.columns):
        keep &= ~((df["group_type"] == "Department") & df["group_value"].isin(names))
    return df[keep]


def complementary_suppression(con, df, period, parent, child, size, universe_sql, depts) -> tuple:
    """Per period and parent: if exactly ONE group of the universe is missing from df, drop the smallest visible
    group too (smallest = lowest average size over all periods, so it is the same group every time)."""
    uni = con.execute(universe_sql).df()
    if "department_id" in parent:      # departments left out of the release are not 'hidden groups' here
        uni = uni[~uni["department_id"].isin(set(depts.department_id))]
    if "group_type" in parent:
        uni = uni[~((uni["group_type"] == "Department") & uni["group_value"].isin(set(depts.department_name)))]
    for c in period:
        if c in df.columns:
            uni[c] = pd.to_datetime(uni[c]).dt.date
            df = df.assign(**{c: pd.to_datetime(df[c]).dt.date})
    keys = period + parent
    shown = df[keys + [child]].drop_duplicates()
    m = uni.merge(shown.assign(_shown=True), on=keys + [child], how="left")
    m = m[m[keys].apply(tuple, axis=1).isin(set(shown[keys].apply(tuple, axis=1)))]   # only periods/parents shown
    rank = uni.groupby((parent or []) + [child])["n"].mean().rename("_avg").reset_index()
    drop = []
    for k, g in m.groupby(keys):
        hidden = g[g["_shown"].isna()]
        if len(hidden) != 1:
            continue
        vis = g[g["_shown"].notna()].merge(rank, on=(parent or []) + [child], how="left")
        if vis.empty:
            continue
        victim = vis.sort_values(["_avg", child]).iloc[0]
        drop.append(tuple(victim[c] for c in keys + [child]))
    if not drop:
        return df, 0
    mask = df[keys + [child]].apply(tuple, axis=1).isin(set(drop))
    return df[~mask], int(mask.sum())


def content_hash(df: pd.DataFrame) -> str:
    stable = df.drop(columns=[c for c in df.columns if c in VOLATILE])
    return hashlib.sha256(pd.util.hash_pandas_object(stable, index=False).values.tobytes()
                          + "|".join(map(str, stable.columns)).encode()).hexdigest()


def run(db_path=DB_PATH, out_dir=PUBLISHED_DIR) -> bool:
    if not db_path.exists():
        print(f"No warehouse at {db_path}. Run python run_pipeline.py first.")
        return False
    con = duckdb.connect(str(db_path), read_only=True)
    stamp = con.execute("SELECT * FROM metrics.t16_report_stamp").df().iloc[0]
    if int(stamp.blocking_failures) > 0:
        print("A BLOCK-level quality check failed. Nothing is published.")
        return False
    depts = complement_departments(con)
    specs = {v: s for v, *s in GROUP_VIEWS}
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    old = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"files": {}}

    files, dropped, changed = {}, {}, []
    for obj in published_objects(con):
        df = con.execute(f"SELECT * FROM {obj}").df()
        n0 = len(df)
        df = df.drop(columns=[c for c in DROP_COLUMNS.get(obj, []) if c in df.columns])
        if obj != "metrics.t18_explorer":           # the explorer already holds the complement as hidden rows
            df = drop_departments(df, depts)
        if obj in specs:
            df, n = complementary_suppression(con, df, *specs[obj], depts)
        # parallel sums can differ in the last binary digit between runs; 6 decimals keeps every value exact to far
        # below a paisa and makes the release byte-stable, so the refresh never commits noise
        floats = df.select_dtypes(include="float").columns
        df[floats] = df[floats].round(6) + 0.0      # + 0.0 also turns -0.0 into 0.0 (same number, different bits)
        df = df.sort_values(list(df.columns), na_position="last", kind="mergesort").reset_index(drop=True)
        if n0 != len(df):
            dropped[obj] = n0 - len(df)
        name = obj.replace(".", "__") + ".parquet"
        h = content_hash(df)
        path = out_dir / name
        if old["files"].get(name, {}).get("content_hash") != h or not path.exists():
            df.to_parquet(path, index=False)
            changed.append(name)
        files[name] = {"object": obj, "rows": len(df), "bytes": path.stat().st_size, "content_hash": h}

    gone = [f for f in old["files"] if f not in files]
    for f in gone:
        (out_dir / f).unlink(missing_ok=True)
    total = sum(f["bytes"] for f in files.values())
    if not changed and not gone and manifest_path.exists():
        print(f"Published data unchanged ({len(files)} files, {total / 1024:,.0f} KB). Nothing to commit.")
        return True

    manifest = {
        "published_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_cutoff": str(pd.Timestamp(stamp.cutoff_date).date()),
        "source_load_run_id": stamp.load_run_id,
        "source_loaded_at_utc": str(pd.Timestamp(stamp.loaded_at)),
        "total_bytes": total,
        "complement_departments": sorted(depts.department_name),
        "rows_left_out_by_disclosure_control": dropped,
        "files": dict(sorted(files.items())),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, default=str) + "\n")
    print(f"Published {len(files)} files, {total / 1024:,.0f} KB (limit on the free host: 200 MB) to {out_dir}")
    print(f"  changed: {len(changed)} files; removed: {len(gone)}")
    print(f"  complementary suppression: {', '.join(manifest['complement_departments']) or 'none'} left out of department views;"
          f" {sum(dropped.values())} rows left out in {len(dropped)} views")
    return True


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
