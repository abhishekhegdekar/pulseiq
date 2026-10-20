"""Task 1 (PQ-01) - ETL pipeline with data contracts.

    Extract   : every CSV in 03_Data/csv  ->  schema raw        (untouched copy, never edited)
    Transform : every row is checked against its contract (pipeline/contracts.py)
    Load      : rows that pass  ->  schema staging   (typed, clean)
                rows that fail  ->  schema quarantine (same row + a written reason)
    Audit     : audit.etl_load_summary  (rows in / passed / quarantined, per table, latest run)
                audit.etl_load_history  (the same, kept for every run)
                audit.etl_run_log       (one line per run: start, finish, status)
                audit.etl_warnings      (schema drift, e.g. an unexpected new column)

Run from the repository folder:   python -m pipeline.etl
Safe to re-run: every run rebuilds raw/staging/quarantine from the files, so nothing is doubled.
"""
import sys
import uuid
from datetime import datetime, timezone

import duckdb

from pipeline.config import CSV_DIR, DB_PATH, REFERENCE_TABLES, ident, sql_str
from pipeline.contracts import CONTRACTS, ROW_RULES


class ContractError(Exception):
    """Raised when a feed breaks its contract so badly that loading it would be unsafe."""


def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# --------------------------------------------------------------------------------------------
# 1. Turn one column contract into SQL tests. Each test is (sql_that_is_TRUE_for_a_bad_row, reason)
# --------------------------------------------------------------------------------------------
def column_tests(col: str, spec: dict) -> list[tuple[str, str]]:
    c = ident(col)
    txt = f"CAST({c} AS VARCHAR)"
    num = f"TRY_CAST({txt} AS DOUBLE)"
    tests = []

    if not spec["nullable"]:
        tests.append((f"{c} IS NULL", f"{col} is empty but must not be"))

    t = spec["type"]
    if t == "INTEGER":
        tests.append((f"{c} IS NOT NULL AND ({num} IS NULL OR {num} <> ROUND({num}))", f"{col} is not a whole number"))
    elif t == "DECIMAL":
        tests.append((f"{c} IS NOT NULL AND {num} IS NULL", f"{col} is not a number"))
    elif t == "DATE":
        tests.append((f"{c} IS NOT NULL AND TRY_CAST({txt} AS DATE) IS NULL", f"{col} is not a valid date"))
    elif t == "TIMESTAMP":
        tests.append((f"{c} IS NOT NULL AND TRY_CAST({txt} AS TIMESTAMP) IS NULL", f"{col} is not a valid timestamp"))

    if "allowed" in spec:
        values = ", ".join(sql_str(v) for v in spec["allowed"])
        tests.append((f"{c} IS NOT NULL AND {txt} NOT IN ({values})", f"{col} is not one of the allowed values"))
    if "allowed_num" in spec:
        values = ", ".join(str(v) for v in spec["allowed_num"])
        tests.append((f"{c} IS NOT NULL AND {num} NOT IN ({values})", f"{col} is not one of the allowed values"))
    if "regex" in spec:
        tests.append((f"{c} IS NOT NULL AND NOT regexp_full_match({txt}, {sql_str(spec['regex'])})",
                      f"{col} has the wrong format"))
    if "min" in spec:
        tests.append((f"{num} < {spec['min']}", f"{col} is below {spec['min']}"))
    if "max" in spec:
        tests.append((f"{num} > {spec['max']}", f"{col} is above {spec['max']}"))
    if spec.get("unique"):
        tests.append((f"{c} IS NOT NULL AND COUNT(*) OVER (PARTITION BY {c}) > 1", f"{col} is duplicated"))
    return tests


def cast_expr(col: str, spec: dict) -> str:
    """How a column is typed when it moves into staging."""
    c = ident(col)
    txt = f"CAST({c} AS VARCHAR)"
    return {
        "INTEGER": f"CAST(CAST({txt} AS DOUBLE) AS BIGINT)",
        "DECIMAL": f"CAST({txt} AS DOUBLE)",
        "DATE": f"CAST({txt} AS DATE)",
        "TIMESTAMP": f"CAST({txt} AS TIMESTAMP)",
        "TEXT": txt,
    }[spec["type"]] + f" AS {c}"


# --------------------------------------------------------------------------------------------
# 2. Load one table
# --------------------------------------------------------------------------------------------
def load_table(con, table: str, csv_path, run_id: str) -> dict:
    # EXTRACT: an untouched copy. sample_size=-1 reads the whole file before choosing column types,
    # so a bad value on the last line turns the column into text instead of crashing the load.
    con.execute(f"CREATE OR REPLACE TABLE raw.{ident(table)} AS "
                f"SELECT * FROM read_csv({sql_str(csv_path)}, header=true, sample_size=-1)")
    rows_in = con.execute(f"SELECT COUNT(*) FROM raw.{ident(table)}").fetchone()[0]
    file_cols = [r[0] for r in con.execute(f"DESCRIBE raw.{ident(table)}").fetchall()]

    contract = CONTRACTS.get(table)
    if contract is None:
        # Reference sheet (dictionary, catalog ...). Kept in raw and copied to staging as it is.
        con.execute(f"CREATE OR REPLACE TABLE staging.{ident(table)} AS SELECT * FROM raw.{ident(table)}")
        con.execute(f"DROP TABLE IF EXISTS quarantine.{ident(table)}")
        return dict(table_name=table, contract="reference sheet - no contract", rows_in=rows_in,
                    rows_passed=rows_in, rows_quarantined=0)

    # SCHEMA DRIFT. Missing promised column = stop (we cannot trust the feed).
    # Unexpected new column = warn, keep it in raw, do not pass it on (nobody has promised what it means).
    missing = [c for c in contract if c not in file_cols]
    extra = [c for c in file_cols if c not in contract]
    if missing:
        raise ContractError(f"{table}: promised column(s) missing from the file: {missing}. Load stopped.")
    for col in extra:
        msg = f"{table}: unexpected new column '{col}' - kept in raw, not loaded to staging"
        print("  WARNING:", msg)
        con.execute("INSERT INTO audit.etl_warnings VALUES (?, ?, ?, ?)", [run_id, table, msg, now_utc()])

    # TRANSFORM: one CASE per test; concat_ws joins the reasons of every failed test ('' when none failed)
    cases = [f"CASE WHEN {bad} THEN {sql_str(reason)} END"
             for col, spec in contract.items() for bad, reason in column_tests(col, spec)]
    # same-row rules compare typed values, so they only run when both values are valid
    cases += [f"CASE WHEN TRY({bad}) THEN {sql_str(reason)} END" for bad, reason in ROW_RULES.get(table, [])]
    con.execute(f"""CREATE OR REPLACE TEMP TABLE _checked AS
                    SELECT *, concat_ws('; ', {', '.join(cases)}) AS _reason FROM raw.{ident(table)}""")

    # LOAD
    typed_cols = ", ".join(cast_expr(c, s) for c, s in contract.items())
    con.execute(f"CREATE OR REPLACE TABLE staging.{ident(table)} AS "
                f"SELECT {typed_cols} FROM _checked WHERE _reason = ''")
    con.execute(f"""CREATE OR REPLACE TABLE quarantine.{ident(table)} AS
                    SELECT * EXCLUDE (_reason), _reason AS quarantine_reason,
                           {sql_str(run_id)} AS run_id, now() AS quarantined_at
                    FROM _checked WHERE _reason <> ''""")
    passed = con.execute(f"SELECT COUNT(*) FROM staging.{ident(table)}").fetchone()[0]
    quarantined = con.execute(f"SELECT COUNT(*) FROM quarantine.{ident(table)}").fetchone()[0]
    return dict(table_name=table, contract=f"{len(contract)} columns checked", rows_in=rows_in,
                rows_passed=passed, rows_quarantined=quarantined)


# --------------------------------------------------------------------------------------------
# 3. Run everything
# --------------------------------------------------------------------------------------------
def setup(con):
    for schema in ("raw", "staging", "quarantine", "audit"):
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    con.execute("""CREATE TABLE IF NOT EXISTS audit.etl_run_log (
                     run_id VARCHAR, started_at TIMESTAMP, finished_at TIMESTAMP, status VARCHAR, message VARCHAR)""")
    con.execute("""CREATE TABLE IF NOT EXISTS audit.etl_warnings (
                     run_id VARCHAR, table_name VARCHAR, message VARCHAR, logged_at TIMESTAMP)""")
    con.execute("""CREATE TABLE IF NOT EXISTS audit.etl_load_history (
                     run_id VARCHAR, table_name VARCHAR, contract VARCHAR, rows_in BIGINT, rows_passed BIGINT,
                     rows_quarantined BIGINT, balanced BOOLEAN, loaded_at TIMESTAMP)""")


def run(db_path=DB_PATH, csv_dir=CSV_DIR) -> bool:
    run_id = "RUN-" + now_utc().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
    started = now_utc()
    con = duckdb.connect(str(db_path))
    setup(con)
    files = sorted(csv_dir.glob("*.csv"))
    print(f"PulseIQ ETL  {run_id}\n  source : {csv_dir}\n  target : {db_path}\n  files  : {len(files)}\n")

    results = []
    try:
        for f in files:
            results.append(load_table(con, f.stem, str(f), run_id))
    except Exception as e:  # record the failure, then stop
        con.execute("INSERT INTO audit.etl_run_log VALUES (?, ?, ?, 'FAILED', ?)", [run_id, started, now_utc(), str(e)])
        con.close()
        print("\nETL FAILED:", e)
        return False

    con.execute("""CREATE OR REPLACE TABLE audit.etl_load_summary (
                     run_id VARCHAR, table_name VARCHAR, contract VARCHAR, rows_in BIGINT, rows_passed BIGINT,
                     rows_quarantined BIGINT, balanced BOOLEAN, loaded_at TIMESTAMP)""")
    loaded_at = now_utc()
    for r in results:
        row = [run_id, r["table_name"], r["contract"], r["rows_in"], r["rows_passed"], r["rows_quarantined"],
               r["rows_in"] == r["rows_passed"] + r["rows_quarantined"], loaded_at]
        con.execute("INSERT INTO audit.etl_load_summary VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)
        con.execute("INSERT INTO audit.etl_load_history VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)

    all_balanced = all(r["rows_in"] == r["rows_passed"] + r["rows_quarantined"] for r in results)
    status = "SUCCESS" if all_balanced else "FAILED"
    con.execute("INSERT INTO audit.etl_run_log VALUES (?, ?, ?, ?, ?)",
                [run_id, started, now_utc(), status, f"{len(results)} tables loaded"])

    # Print the count summary (this is the screenshot for the report)
    print(f"{'table':<28}{'rows in':>9}{'passed':>9}{'quarantined':>13}  in = passed + quarantined?")
    print("-" * 82)
    for r in results:
        ok = "yes" if r["rows_in"] == r["rows_passed"] + r["rows_quarantined"] else "NO  <-- investigate"
        print(f"{r['table_name']:<28}{r['rows_in']:>9,}{r['rows_passed']:>9,}{r['rows_quarantined']:>13,}  {ok}")
    print("-" * 82)
    tot = lambda k: sum(r[k] for r in results)
    print(f"{'TOTAL':<28}{tot('rows_in'):>9,}{tot('rows_passed'):>9,}{tot('rows_quarantined'):>13,}")
    print(f"\nRun {run_id}: {status}. Details in audit.etl_load_summary and quarantine.<table>.")
    con.close()
    return all_balanced


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
