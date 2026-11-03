"""One command for the whole Phase 1 back end:

    python run_pipeline.py

  1. ETL + contracts        (pipeline/etl.py)        raw -> staging / quarantine, count summary
  2. Star-schema warehouse  (pipeline/warehouse.py)  wh.*, orphan check, row-count reconciliation
  3. Metric layer           (pipeline/metrics.py)    metrics.* views + metric_catalog
  4. Quality gatekeeper     (pipeline/dq_checks.py)  14 checks, dq.dq_results, dq.dq_exceptions
  5. Payroll reconciliation (pipeline/reconcile_payroll.py)  totals vs the PQ-09 answer key (if the vault is present)
  6. Finance tie-out        (pipeline/reconcile_finance.py)  P&L, bank, receivables vs the answer key (if present)
  7. Department comparison  (pipeline/reconcile_dept.py)     department x month vs the PQ-13 reference (if present)

Stops at the first step that fails. Close the Streamlit app before running (DuckDB allows one writer).
"""
import sys

from pipeline import dq_checks, etl, metrics, reconcile_dept, reconcile_finance, reconcile_payroll, warehouse


def banner(text):
    print("\n" + "=" * 82 + f"\n{text}\n" + "=" * 82)


def main() -> int:
    banner("STEP 1 of 7  ETL + data contracts")
    if not etl.run():
        return 1
    banner("STEP 2 of 7  Star-schema warehouse")
    if not warehouse.run():
        return 1
    banner("STEP 3 of 7  Governed metric layer")
    if not metrics.run():
        return 1
    banner("STEP 4 of 7  Data quality gatekeeper")
    results = dq_checks.run()
    if dq_checks.blocked(results):
        print("\nPIPELINE BLOCKED by a BLOCK-level quality check. Dashboards must not be refreshed.")
        return 1
    banner("STEP 5 of 7  Payroll reconciliation (Task 9)")
    if not reconcile_payroll.run():
        print("\nPayroll does not reconcile to the answer key: check dq.payroll_reconciliation before publishing.")
        return 1
    banner("STEP 6 of 7  Finance tie-out (Task 11)")
    if not reconcile_finance.run():
        print("\nFinance does not tie to the answer key: check dq.finance_tieout before publishing.")
        return 1
    banner("STEP 7 of 7  Department comparison (Task 13)")
    reconcile_dept.run()      # differences are reported and explained in writing, they do not stop the load
    banner("PIPELINE FINISHED - start the dashboard with:  streamlit run app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
