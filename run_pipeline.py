"""One command for the whole Phase 1 back end:

    python run_pipeline.py

  1. ETL + contracts        (pipeline/etl.py)        raw -> staging / quarantine, count summary
  2. Star-schema warehouse  (pipeline/warehouse.py)  wh.*, orphan check, row-count reconciliation
  3. Metric layer           (pipeline/metrics.py)    metrics.* views + metric_catalog
  4. Quality gatekeeper     (pipeline/dq_checks.py)  14 checks, dq.dq_results, dq.dq_exceptions
  5. Payroll reconciliation (pipeline/reconcile_payroll.py)  totals vs the PQ-09 answer key (if the vault is present)

Stops at the first step that fails. Close the Streamlit app before running (DuckDB allows one writer).
"""
import sys

from pipeline import dq_checks, etl, metrics, reconcile_payroll, warehouse


def banner(text):
    print("\n" + "=" * 82 + f"\n{text}\n" + "=" * 82)


def main() -> int:
    banner("STEP 1 of 5  ETL + data contracts")
    if not etl.run():
        return 1
    banner("STEP 2 of 5  Star-schema warehouse")
    if not warehouse.run():
        return 1
    banner("STEP 3 of 5  Governed metric layer")
    if not metrics.run():
        return 1
    banner("STEP 4 of 5  Data quality gatekeeper")
    results = dq_checks.run()
    if dq_checks.blocked(results):
        print("\nPIPELINE BLOCKED by a BLOCK-level quality check. Dashboards must not be refreshed.")
        return 1
    banner("STEP 5 of 5  Payroll reconciliation (Task 9)")
    if not reconcile_payroll.run():
        print("\nPayroll does not reconcile to the answer key: check dq.payroll_reconciliation before publishing.")
        return 1
    banner("PIPELINE FINISHED - start the dashboard with:  streamlit run app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
