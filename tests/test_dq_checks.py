"""Task 3 - "Testing a test".

For every one of the 14 checks: copy the database, plant ONE deliberately bad row in the copy,
run that check, and prove it now finds more bad rows than before. A check that cannot fail
is checking nothing.

Run from the repository folder (after run_pipeline.py):   python -m tests.test_dq_checks
The real database is never touched; each test works on a temporary copy.
"""
import shutil
import sys
import tempfile
from pathlib import Path

import duckdb

from pipeline import dq_checks
from pipeline.config import DB_PATH

# check id -> SQL that plants one bad row in the COPY of the database
PLANT = {
    "DQ-C01": """INSERT INTO wh.fact_ledger (line_id, entry_id, date_key, entry_date, posting_period, financial_year,
                   account_code, debit, credit, signed_amount_debit_positive, source_type, source_id)
                 VALUES ('JL-TEST1', 'JE-TEST1', 20250430, '2025-04-30', '2025-04', '2025-26', 5001, 1000, 0, 1000,
                         'MANUAL', 'TEST')""",
    "DQ-C02": """INSERT INTO wh.fact_ledger (line_id, entry_id, date_key, entry_date, posting_period, financial_year,
                   account_code, debit, credit, signed_amount_debit_positive, source_type, source_id)
                 VALUES ('JL-TEST2', 'JE-TEST2', 20250430, '2025-04-30', '2025-04', '2025-26', 1001, 50, 0, 50,
                         'MANUAL', 'TEST')""",
    "DQ-C03": """INSERT INTO wh.fact_payroll SELECT * REPLACE ('PI-TEST1' AS payroll_item_id)
                 FROM wh.fact_payroll WHERE payroll_item_id = 'PI-000001'""",
    "DQ-C04": """INSERT INTO wh.fact_attendance_monthly SELECT * REPLACE ('FA-TEST1' AS attendance_fact_id,
                   'EMP-0000' AS employee_id) FROM wh.fact_attendance_monthly WHERE attendance_fact_id = 'FA-00001'""",
    "DQ-C05": """INSERT INTO wh.fact_attendance_monthly SELECT a.* REPLACE ('FA-TEST2' AS attendance_fact_id,
                   CAST(last_day(d.exit_date + INTERVAL 2 MONTH) AS DATE) AS period_end_date)
                 FROM wh.fact_attendance_monthly a
                 JOIN wh.dim_employee d ON d.employee_id = a.employee_id AND d.is_current = 'Y'
                 WHERE d.exit_date IS NOT NULL ORDER BY a.attendance_fact_id LIMIT 1""",
    "DQ-C06": """UPDATE wh.fact_payroll SET lop_days = lop_days + 3 WHERE payroll_item_id = 'PI-000001'""",
    "DQ-C07": """UPDATE wh.fact_invoice SET amount_paid = total_amount + 500, balance_due = -500
                 WHERE invoice_id = 'INV-00001'""",
    "DQ-C08": """UPDATE wh.fact_expense SET total_amount = total_amount + 1 WHERE expense_id = 'EXP-00001'""",
    "DQ-C09": """UPDATE wh.fact_task SET completed_date = started_date - INTERVAL 1 DAY
                 WHERE task_id = 'TASK-00001'""",
    "DQ-C10": """UPDATE wh.fact_leave SET end_date = start_date - INTERVAL 1 DAY WHERE leave_request_id = 'LR-000137'""",
    "DQ-C11": """UPDATE wh.fact_attrition_risk SET as_of_date = as_of_date - INTERVAL 30 DAY
                 WHERE prediction_id = 'AR-0001'""",
    "DQ-C12": """INSERT INTO wh.dim_employee SELECT * REPLACE (999999 AS employee_key, valid_from - INTERVAL 5 DAY AS valid_from)
                 FROM wh.dim_employee WHERE employee_id = 'EMP-0002' AND is_current = 'Y'""",
    "DQ-C13": """UPDATE audit.etl_run_log SET finished_at = finished_at - INTERVAL 3 DAY""",
    "DQ-C14": """CREATE SCHEMA IF NOT EXISTS metrics;
                 CREATE OR REPLACE VIEW metrics.zz_test_leaky_view AS
                 SELECT 'D00' AS department_id, 1 AS group_size, 5 AS min_group_size""",
}


def bad_rows(db, check_id):
    return dq_checks.run(db_path=db, only={check_id}, quiet=True)[check_id][0]


def main() -> int:
    if not DB_PATH.exists():
        print("Run  python run_pipeline.py  first.")
        return 1
    assert set(PLANT) == {c["id"] for c in dq_checks.CHECKS}, "every check needs a planted bad row"
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        print(f"{'check':<8}{'before':>8}{'after':>8}  result")
        for check_id, plant_sql in PLANT.items():
            db = Path(tmp) / f"{check_id}.duckdb"
            shutil.copy(DB_PATH, db)
            before = bad_rows(db, check_id)
            con = duckdb.connect(str(db))
            con.execute(plant_sql)
            con.close()
            after = bad_rows(db, check_id)
            ok = after > before
            failures += not ok
            print(f"{check_id:<8}{before:>8}{after:>8}  {'PASS - the check caught the planted row' if ok else 'FAIL'}")
    print(f"\n{len(PLANT) - failures} of {len(PLANT)} checks proved they can fail.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
