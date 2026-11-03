"""Task 4 (PQ-04) - Build the governed metric layer from sql/metric_views.sql and prove every view works.

Run from the repository folder (after the quality checks):   python -m pipeline.metrics
"""
import sys

import duckdb

from pipeline.config import DB_PATH, SQL_DIR
from pipeline.dq_checks import setup as dq_setup


def run(db_path=DB_PATH) -> bool:
    con = duckdb.connect(str(db_path))
    dq_setup(con)  # the clean layer reads dq.dq_exceptions, so make sure it exists
    con.execute((SQL_DIR / "metric_views.sql").read_text())
    # Task views, one file per task (t06_attendance.sql ... t15_scorecard.sql), built on top of the 28 metrics
    task_files = sorted(SQL_DIR.glob("t[0-9][0-9]_*.sql"))
    for f in task_files:
        con.execute(f.read_text())

    cat = con.execute("SELECT metric_id, metric_name, view_name, owner, min_group_size, view_exists "
                      "FROM metrics.metric_catalog").df()
    rows = []
    for _, r in cat.iterrows():
        n = con.execute(f"SELECT COUNT(*) FROM {r.view_name}").fetchone()[0] if r.view_exists else 0
        rows.append(n)
    cat["rows"] = rows
    print("METRIC CATALOG")
    print(cat.to_string(index=False))
    missing = cat[(~cat.view_exists) | (cat.rows == 0)]
    print(f"\n{len(cat) - len(missing)} of {len(cat)} metric views exist and return data.")
    for _, r in missing.iterrows():
        print("  check:", r.metric_id, r.view_name)

    # Task views (Phases 2 and 3): every view must exist and return data
    task_views = con.execute("""SELECT table_name FROM information_schema.tables
                                WHERE table_schema = 'metrics' AND regexp_matches(table_name, '^t[0-9]{2}_')
                                ORDER BY 1""").fetchall()
    empty = []
    if task_views:
        print("\nTASK VIEWS (Phases 2 and 3)")
        for (v,) in task_views:
            n = con.execute(f"SELECT COUNT(*) FROM metrics.{v}").fetchone()[0]
            print(f"  metrics.{v:<42}{n:>7} rows")
            if n == 0:
                empty.append(v)
        print(f"{len(task_views) - len(empty)} of {len(task_views)} task views return data "
              f"({', '.join(f.name for f in task_files)}).")
    con.close()
    return missing.empty and not empty


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
