"""Task 1 - prove the ETL quarantines bad rows with a reason, handles a new column, and is safe to re-run.

Builds a temporary copy of the CSV folder, breaks a few rows on purpose, runs the ETL into a
temporary database and checks the result. Your real data and database are never touched.

Run from the repository folder:   python -m tests.test_etl
"""
import csv
import shutil
import sys
import tempfile
from pathlib import Path

import duckdb

from pipeline import etl
from pipeline.config import CSV_DIR


def edit_csv(path: Path, change):
    rows = list(csv.DictReader(path.open()))
    fields = list(rows[0].keys())
    rows, fields = change(rows, fields)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    checks = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        csv_dir = tmp / "csv"
        shutil.copytree(CSV_DIR, csv_dir)

        # 1. three broken rows in fact_anomaly: bad score, bad flag, duplicate id
        def break_anomaly(rows, fields):
            rows[0]["anomaly_score"] = "1.7"            # contract: 0 to 1
            rows[1]["flagged"] = "maybe"                # contract: Y or N
            rows.append(dict(rows[2]))                  # contract: result_id unique
            return rows, fields
        edit_csv(csv_dir / "fact_anomaly.csv", break_anomaly)

        # 2. a text value in a number column of fact_payroll
        def break_payroll(rows, fields):
            rows[0]["gross_pay"] = "twelve thousand"
            return rows, fields
        edit_csv(csv_dir / "fact_payroll.csv", break_payroll)

        # 3. an unexpected new column in fact_leave
        def add_column(rows, fields):
            for r in rows:
                r["surprise_column"] = "x"
            return rows, fields + ["surprise_column"]
        edit_csv(csv_dir / "fact_leave.csv", add_column)

        db = tmp / "test.duckdb"
        assert etl.run(db_path=db, csv_dir=csv_dir), "ETL should still succeed"
        assert etl.run(db_path=db, csv_dir=csv_dir), "second run should also succeed"   # re-run safety

        con = duckdb.connect(str(db), read_only=True)
        q = lambda sql: con.execute(sql).fetchall()
        anomaly_q = q("SELECT quarantine_reason FROM quarantine.fact_anomaly")
        checks.append(("fact_anomaly: 4 rows quarantined (score, flag, 2 duplicates)", len(anomaly_q) == 4))
        checks.append(("every quarantined row has a reason", all(r[0] for r in anomaly_q)))
        checks.append(("payroll text-in-number row quarantined",
                       q("SELECT COUNT(*) FROM quarantine.fact_payroll WHERE quarantine_reason LIKE '%gross_pay%'")[0][0] == 1))
        checks.append(("new column produced a warning",
                       q("SELECT COUNT(*) FROM audit.etl_warnings WHERE message LIKE '%surprise_column%'")[0][0] >= 1))
        checks.append(("new column NOT passed to staging",
                       "surprise_column" not in [r[0] for r in q("DESCRIBE staging.fact_leave")]))
        checks.append(("rows in = passed + quarantined for every table",
                       q("SELECT bool_and(balanced) FROM audit.etl_load_summary")[0][0]))
        checks.append(("re-run did not double any table",
                       q("SELECT COUNT(*) FROM staging.fact_leave")[0][0] == 3441))
        con.close()

        # 4. a promised column missing -> the load must stop
        def drop_column(rows, fields):
            for r in rows:
                r.pop("run_id")
            return rows, [f for f in fields if f != "run_id"]
        edit_csv(csv_dir / "fact_payroll.csv", drop_column)
        checks.append(("missing contract column stops the load", etl.run(db_path=tmp / "t2.duckdb", csv_dir=csv_dir) is False))

    print("\nETL TESTS")
    for name, ok in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
