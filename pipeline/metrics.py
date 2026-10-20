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
    con.close()
    return missing.empty


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
