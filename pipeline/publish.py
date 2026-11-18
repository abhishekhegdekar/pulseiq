"""Task 17 (PQ-17) - Publish the PUBLIC release of the data: governed aggregates only, as small Parquet files.

    python -m pipeline.publish            # after python run_pipeline.py

The live dashboard, the API and the scheduled refresh read these files from the repository (data/published/), never
the warehouse. What goes out and what stays in:

  PUBLISHED   every metrics.* view (aggregates, small groups already hidden) and the latest quality-check summary
  NEVER       raw, staging, warehouse (wh), clean and quarantine tables: they hold one row per person, per payslip,
              per invoice. dq.dq_exceptions (ids of bad records). Anything built from the course answer keys
              (04_Validation_Vault stays local by its own rule).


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

def published_objects(con) -> list:
    rows = con.execute("""SELECT table_schema || '.' || table_name FROM information_schema.tables
                          WHERE table_schema IN ('metrics', 'dq') ORDER BY 1""").fetchall()
    return [r[0] for r in rows if r[0] not in NEVER_PUBLISH]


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
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    old = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"files": {}}

    files, changed = {}, []
    for obj in published_objects(con):
        df = con.execute(f"SELECT * FROM {obj}").df()
        df = df.drop(columns=[c for c in DROP_COLUMNS.get(obj, []) if c in df.columns])
        # parallel sums can differ in the last binary digit between runs; 6 decimals keeps every value exact to far
        # below a paisa and makes the release byte-stable, so the refresh never commits noise
        floats = df.select_dtypes(include="float").columns
        df[floats] = df[floats].round(6) + 0.0      # + 0.0 also turns -0.0 into 0.0 (same number, different bits)
        df = df.sort_values(list(df.columns), na_position="last", kind="mergesort").reset_index(drop=True)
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
        "files": dict(sorted(files.items())),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, default=str) + "\n")
    print(f"Published {len(files)} files, {total / 1024:,.0f} KB (limit on the free host: 200 MB) to {out_dir}")
    print(f"  changed: {len(changed)} files; removed: {len(gone)}")
    return True


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
