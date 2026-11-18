# PulseIQ v1.0.0-rc1 - release candidate

Release candidate 1 of PulseIQ: warehouse, metric layer, 11-page dashboard and monthly report pack, packaged to run
on any computer with Python 3.12. "rc" means: complete and tested, waiting for the go-live checks in Task 17.

## New in this release (Task 16)
* **Monthly report pack:** `python build_report.py --month YYYY-MM` makes a PDF (5 sections: scorecard, headcount and
  attrition, payroll vs budget, profit and loss, cash and receivables) and an Excel file with the same tables.
  Every page shows the report period, trend window and data cut-off. Works for all 18 months from Apr 2025 to Sep 2026.
* **Data cut-off from the data:** `metrics.t16_report_stamp` and `metrics.t16_feed_freshness` (`sql/t16_report.sql`).
* **Schedule:** `.github/workflows/monthly_report.yml`, at 09:00 India time on the 3rd of each month, plus run-by-hand.
* **Tests on every pull request:** `.github/workflows/tests.yml`.
* **Pinned versions:** `requirements.txt` (exact versions) and `requirements-lock.txt` (every sub-dependency).

## Fixed
* **A new department was silently dropped.** Data contracts listed the departments D00-D10 by name, so rows for a new
  department were quarantined and its payroll left out of every total, while the pipeline still said FINISHED
  (test data: Rs 5.71 L of one month's payroll disappeared). Contracts now check the code format (`D` + 2 digits);
  the warehouse orphan check still catches codes that are not in `dim_department`.
* **Unbudgeted payroll vanished from budget vs actual.** The view started from the budget table, so a department that
  was paid but had no budget line yet was missing from the table and from the company total. It now stays in with
  status `No budget`; the Budget page shows it as "no budget" instead of crashing.
* Both fixes leave every existing number unchanged (checked row by row on 7 views).

## Upgrade
```bash
git pull
pip install -r requirements.txt     # adds matplotlib; pins every version
python run_pipeline.py              # builds the new t16 views
```

## Known limitations
* The dashboard home page still shows the cut-off as typed text (switched in Task 17).
* The pack is kept as a GitHub Actions download; it is not emailed (optional level-up).
* Reconciliation against the course answer keys only runs where the local vault folder exists.

## Checks before tagging
- [x] `python run_pipeline.py` on a fresh clone
- [x] all tests: ETL, 14 DQ checks, hand checks, Phase 2 (17/17), Phase 3 (23/23), new department (5/5)
- [x] pack builds for every month
- [x] clean-machine run from the README (docs/clean_machine_test.md)
