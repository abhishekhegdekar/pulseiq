"""Task 3 (PQ-03) - Data quality gatekeeper.

The 14 checks of dq_checks_catalog, each written as SQL that RETURNS THE BAD ROWS
(columns: record_id, detail). No rows back = PASS.

Outputs
  dq.dq_results      one line per check per run: check, table, bad rows, status, action, run time (kept for every run)
  dq.v_dq_latest     the latest run only - this is the manager report
  dq.dq_exceptions   the bad record ids of the latest run. The metric views use it to leave bad rows out.

What happens when a check fails (my decision, see docs/decisions.md):
  BLOCK         stop: the run exits with an error and dashboards must not be refreshed
  EXCLUDE_ROWS  the bad rows are isolated: they stay in the warehouse but every metric leaves them out
  ALERT         critical, cannot be fixed row by row: report it to the owner, keep loading
  WARN          report only

Run from the repository folder (after the warehouse):   python -m pipeline.dq_checks
"""
import sys
import uuid
from datetime import datetime, timezone

import duckdb

from pipeline.config import DB_PATH

CHECKS = [
    dict(id="DQ-C02", name="Ledger balanced", table="fact_ledger", severity="Critical", action="BLOCK",
         risk="An entry whose debits and credits differ means money appeared or vanished; every finance number is wrong.",
         sql="""SELECT entry_id AS record_id,
                       'debit - credit = ' || ROUND(SUM(debit) - SUM(credit), 2) AS detail
                FROM wh.fact_ledger GROUP BY entry_id HAVING ABS(SUM(debit) - SUM(credit)) > 0.005"""),
    dict(id="DQ-C03", name="Unique payroll rows", table="fact_payroll", severity="Critical", action="EXCLUDE_ROWS",
         risk="A person paid twice in one run doubles their cost and overstates payroll.",
         # the first row (lowest item id) is the original; every later copy is the bad row
         sql="""SELECT payroll_item_id AS record_id,
                       'duplicate of ' || employee_id || ' in ' || run_id AS detail
                FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY employee_id, run_id ORDER BY payroll_item_id) AS n
                      FROM wh.fact_payroll) WHERE n > 1"""),
    dict(id="DQ-C04", name="No orphan employees", table="all facts", severity="Critical", action="EXCLUDE_ROWS",
         risk="Pay or attendance for a person who does not exist cannot be assigned to any department and may be fraud.",
         sql="""SELECT f.payroll_item_id AS record_id, 'fact_payroll: ' || f.employee_id || ' not in dim_employee' AS detail
                FROM wh.fact_payroll f WHERE f.employee_id NOT IN (SELECT employee_id FROM wh.dim_employee)
                UNION ALL
                SELECT attendance_fact_id, 'fact_attendance_monthly: ' || employee_id FROM wh.fact_attendance_monthly
                WHERE employee_id NOT IN (SELECT employee_id FROM wh.dim_employee)
                UNION ALL
                SELECT leave_request_id, 'fact_leave: ' || employee_id FROM wh.fact_leave
                WHERE employee_id NOT IN (SELECT employee_id FROM wh.dim_employee)
                UNION ALL
                SELECT task_id, 'fact_task: ' || assignee_employee_id FROM wh.fact_task
                WHERE assignee_employee_id NOT IN (SELECT employee_id FROM wh.dim_employee)
                UNION ALL
                SELECT result_id, 'fact_anomaly: ' || employee_id FROM wh.fact_anomaly
                WHERE employee_id NOT IN (SELECT employee_id FROM wh.dim_employee)
                UNION ALL
                SELECT prediction_id, 'fact_attrition_risk: ' || employee_id FROM wh.fact_attrition_risk
                WHERE employee_id NOT IN (SELECT employee_id FROM wh.dim_employee)"""),
    dict(id="DQ-C01", name="Payroll equals ledger", table="fact_payroll vs fact_ledger", severity="Critical",
         action="ALERT",
         risk="If payroll and the books disagree, finance and HR will report different salary cost for the same month.",
         # the payroll side leaves out duplicates (C03) and orphans (C04) first, so this check isolates
         # problems on the ledger side instead of reporting the same payroll problem twice
         sql="""WITH p AS (SELECT strftime(period_end_date, '%Y-%m') AS m, SUM(employer_cost) AS cost
                           FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY employee_id, run_id
                                                              ORDER BY payroll_item_id) AS n
                                 FROM wh.fact_payroll)
                           WHERE n = 1 AND employee_id IN (SELECT employee_id FROM wh.dim_employee)
                           GROUP BY 1),
                     l AS (SELECT posting_period AS m, SUM(signed_amount_debit_positive) AS exp
                           FROM wh.fact_ledger WHERE account_code BETWEEN 5001 AND 5005 GROUP BY 1)
                SELECT p.m AS record_id, 'payroll - ledger = ' || ROUND(p.cost - COALESCE(l.exp, 0), 2) AS detail
                FROM p LEFT JOIN l USING (m) WHERE ABS(p.cost - COALESCE(l.exp, 0)) > 0.01"""),
    dict(id="DQ-C05", name="No attendance after exit", table="fact_attendance_monthly", severity="Warning",
         action="EXCLUDE_ROWS",
         risk="Attendance for someone who already left inflates attendance totals and may hide a payroll error.",
         sql="""SELECT a.attendance_fact_id AS record_id,
                       a.employee_id || ' month ' || a.period_end_date || ' after exit ' || d.exit_date AS detail
                FROM wh.fact_attendance_monthly a
                JOIN wh.dim_employee d ON a.employee_id = d.employee_id AND d.is_current = 'Y'
                WHERE d.exit_date IS NOT NULL AND a.period_end_date > last_day(d.exit_date)"""),
    dict(id="DQ-C06", name="Unpaid leave deducted", table="fact_attendance_monthly vs fact_payroll",
         severity="Warning", action="WARN",
         risk="Unpaid absence that is not deducted means the company pays for days not worked.",
         # unpaid days = full unpaid absence days + half of the unpaid half days (half day counts 0.5)
         sql="""SELECT a.attendance_fact_id AS record_id,
                       'attendance unpaid ' || (a.unpaid_absence_days + 0.5 * a.half_days_unpaid)
                       || ' vs payroll lop ' || p.lop_days AS detail
                FROM wh.fact_attendance_monthly a
                JOIN wh.fact_payroll p ON p.employee_id = a.employee_id AND p.period_end_date = a.period_end_date
                WHERE ABS((a.unpaid_absence_days + 0.5 * a.half_days_unpaid) - p.lop_days) > 0.5"""),
    dict(id="DQ-C07", name="Invoice arithmetic", table="fact_invoice", severity="Warning", action="EXCLUDE_ROWS",
         risk="Paid more than billed or a negative balance makes receivables and cash wrong.",
         sql="""SELECT invoice_id AS record_id,
                       'paid ' || amount_paid || ' of ' || total_amount || ', balance ' || balance_due AS detail
                FROM wh.fact_invoice WHERE amount_paid > total_amount + 0.01 OR balance_due < -0.01"""),
    dict(id="DQ-C08", name="Expense arithmetic", table="fact_expense", severity="Warning", action="WARN",
         risk="A bill whose total is not amount + GST overstates or understates spend.",
         sql="""SELECT expense_id AS record_id,
                       'total - (amount + gst) = ' || ROUND(total_amount - (amount_excl_gst + gst_amount), 2) AS detail
                FROM wh.fact_expense WHERE ABS(total_amount - (amount_excl_gst + gst_amount)) > 0.01"""),
    dict(id="DQ-C09", name="Task dates sensible", table="fact_task", severity="Warning", action="EXCLUDE_ROWS",
         risk="Negative cycle times or Done tasks without a date distort delivery metrics.",
         sql="""SELECT task_id AS record_id, status || ' started ' || COALESCE(CAST(started_date AS VARCHAR), '-')
                       || ' completed ' || COALESCE(CAST(completed_date AS VARCHAR), '-') AS detail
                FROM wh.fact_task WHERE completed_date < started_date OR (status = 'Done' AND completed_date IS NULL)"""),
    dict(id="DQ-C10", name="Leave dates sensible", table="fact_leave", severity="Warning", action="WARN",
         risk="End before start gives negative leave durations.",
         sql="""SELECT leave_request_id AS record_id, 'start ' || start_date || ' end ' || end_date AS detail
                FROM wh.fact_leave WHERE end_date < start_date"""),
    dict(id="DQ-C11", name="AI feeds are fresh", table="fact_attrition_risk, fact_anomaly", severity="Warning",
         action="EXCLUDE_ROWS",
         risk="Old risk scores shown as current mislead HR.",
         # This is a fixed training extract, so freshness is measured against the newest batch in the feed,
         # not against today's clock (scored_at would otherwise always look weeks old).
         sql="""SELECT prediction_id AS record_id, 'as_of ' || as_of_date || ' vs latest '
                       || (SELECT MAX(as_of_date) FROM wh.fact_attrition_risk) AS detail
                FROM wh.fact_attrition_risk
                WHERE as_of_date < (SELECT MAX(as_of_date) FROM wh.fact_attrition_risk) - INTERVAL 7 DAY
                UNION ALL
                SELECT result_id, 'scored_at ' || scored_at || ' more than 24h before latest batch'
                FROM wh.fact_anomaly
                WHERE scored_at < (SELECT MAX(scored_at) FROM wh.fact_anomaly) - INTERVAL 24 HOUR"""),
    dict(id="DQ-C12", name="Dimension history does not overlap", table="dim_employee", severity="Critical",
         action="ALERT",
         risk="If two versions of a person are valid on the same day, a fact can join to both and be counted twice.",
         sql="""SELECT CAST(a.employee_key AS VARCHAR) AS record_id,
                       a.employee_id || ': version ' || a.employee_key || ' ends ' || a.valid_to
                       || ' but version ' || b.employee_key || ' starts ' || b.valid_from AS detail
                FROM wh.dim_employee a JOIN wh.dim_employee b
                  ON a.employee_id = b.employee_id AND a.employee_key < b.employee_key AND a.valid_to >= b.valid_from"""),
    dict(id="DQ-C13", name="Pipeline freshness", table="audit.etl_run_log", severity="Critical", action="BLOCK",
         risk="If the last good load is old, dashboards silently show stale numbers.",
         sql="""SELECT 'latest successful load' AS record_id,
                       COALESCE(CAST(MAX(finished_at) AS VARCHAR), 'never') || ' (UTC)' AS detail
                FROM audit.etl_run_log WHERE status = 'SUCCESS'
                HAVING MAX(finished_at) IS NULL
                    OR MAX(finished_at) < CAST(now() AT TIME ZONE 'UTC' AS TIMESTAMP) - INTERVAL 24 HOUR"""),
    dict(id="DQ-C14", name="Minimum group size", table="metrics.*", severity="Critical", action="BLOCK",
         risk="A group of one person reveals that person's pay or risk score.",
         sql=None),  # built at run time from the metric views, see c14_sql()
]


def c14_sql(con):
    """Every metric view that shows groups carries group_size and min_group_size. A row with
    group_size below the minimum must never be returned."""
    views = [r[0] for r in con.execute("""
        SELECT table_name FROM information_schema.columns
        WHERE table_schema = 'metrics' AND column_name = 'group_size'
          AND table_name IN (SELECT table_name FROM information_schema.columns
                             WHERE table_schema = 'metrics' AND column_name = 'min_group_size')""").fetchall()]
    if not views:
        return None
    return "\nUNION ALL\n".join(
        f"""SELECT '{v}' AS record_id, 'group_size ' || group_size || ' < ' || min_group_size AS detail
            FROM metrics.{v} WHERE group_size < min_group_size""" for v in sorted(views))


def setup(con):
    con.execute("CREATE SCHEMA IF NOT EXISTS dq")
    con.execute("""CREATE TABLE IF NOT EXISTS dq.dq_results (
                     run_id VARCHAR, check_id VARCHAR, check_name VARCHAR, table_name VARCHAR, severity VARCHAR,
                     action VARCHAR, bad_rows BIGINT, status VARCHAR, example VARCHAR, run_at TIMESTAMP)""")
    con.execute("""CREATE TABLE IF NOT EXISTS dq.dq_exceptions (
                     check_id VARCHAR, table_name VARCHAR, record_id VARCHAR, detail VARCHAR)""")
    con.execute("""CREATE OR REPLACE VIEW dq.v_dq_latest AS
                   SELECT check_id, check_name, table_name, severity, action, bad_rows, status, example, run_at
                   FROM dq.dq_results WHERE run_id = (SELECT run_id FROM dq.dq_results ORDER BY run_at DESC LIMIT 1)
                   ORDER BY check_id""")


def run_check(con, check) -> tuple[int, str, list]:
    sql = c14_sql(con) if check["id"] == "DQ-C14" else check["sql"]
    if sql is None:
        return 0, "SKIPPED", []
    rows = con.execute(sql).fetchall()
    return len(rows), ("PASS" if not rows else "FAIL"), rows


def run(db_path=DB_PATH, only=None, quiet=False) -> dict:
    """Run all checks (or only the ids in `only`). Returns {check_id: (bad_rows, status)}."""
    con = duckdb.connect(str(db_path))
    setup(con)
    run_id = "DQ-" + uuid.uuid4().hex[:8]
    run_at = datetime.now(timezone.utc).replace(tzinfo=None)
    ids = [c["id"] for c in CHECKS if not only or c["id"] in only]
    con.execute(f"DELETE FROM dq.dq_exceptions WHERE check_id IN ({', '.join(repr(i) for i in ids)})")
    out = {}
    for check in CHECKS:
        if only and check["id"] not in only:
            continue
        n, status, rows = run_check(con, check)
        out[check["id"]] = (n, status)
        for record_id, detail in rows:
            con.execute("INSERT INTO dq.dq_exceptions VALUES (?, ?, ?, ?)", [check["id"], check["table"], record_id, detail])
        example = f"{rows[0][0]}: {rows[0][1]}" if rows else ""
        con.execute("INSERT INTO dq.dq_results VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [run_id, check["id"], check["name"], check["table"], check["severity"], check["action"],
                     n, status, example[:150], run_at])

    if not quiet:
        df = con.execute("""SELECT check_id, check_name, severity, action, bad_rows, status
                            FROM dq.dq_results WHERE run_id = ? ORDER BY check_id""", [run_id]).df()
        print(f"DATA QUALITY REPORT  {run_id}  ({run_at:%Y-%m-%d %H:%M} UTC)\n")
        print(df.to_string(index=False))
        passed = (df.status == "PASS").sum()
        failed = df[df.status == "FAIL"]
        print(f"\n{passed} of {len(df)} checks passed, {len(failed)} failed.")
        for _, r in failed.iterrows():
            what = {"BLOCK": "LOAD BLOCKED", "EXCLUDE_ROWS": "bad rows excluded from metrics",
                    "ALERT": "owner alerted, load continues", "WARN": "warning only"}[r.action]
            print(f"  {r.check_id} {r.check_name}: {r.bad_rows} bad row(s) -> {what}")
        print("Bad record ids: SELECT * FROM dq.dq_exceptions;")
    con.close()
    return out


def blocked(results) -> bool:
    actions = {c["id"]: c["action"] for c in CHECKS}
    return any(status == "FAIL" and actions[cid] == "BLOCK" for cid, (_, status) in results.items())


if __name__ == "__main__":
    res = run()
    if blocked(res):
        print("\nA BLOCK check failed: do not publish dashboards until it is fixed.")
        sys.exit(1)
