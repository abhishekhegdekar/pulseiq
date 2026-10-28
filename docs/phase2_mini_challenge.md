# Phase 2 mini challenge: one dashboard number, from raw row to chart

**Number:** company attendance rate in **May 2026 = 92.9%** (the orange, lowest point on the Attendance and leave page).

1. **Raw rows:** `fact_attendance_monthly.csv` has 413 rows with `period_end_date = 2026-05-31`, one per employee,
   e.g. `FA-00014`: 20 scheduled days, 19 present, 0 unpaid half days, 1 unpaid absence.
2. **ETL + warehouse:** all 413 pass their data contract (types, ranges) and join to `dim_employee` through
   `employee_key`, so each person's days land in the department they were in that month.
3. **Quality gate:** DQ-C05 excludes 4 attendance rows recorded after an employee left; none is in May 2026, so all
   413 stay in `clean.fact_attendance_monthly`.
4. **Metric layer:** `metrics.t06_attendance_company_month` sums the ingredients: 8,151 scheduled days, 7,551 present
   days, 41 unpaid half days. M13 = (present + 0.5 × half days) ÷ scheduled.
5. **Chart:** the page reads that view and plots it; hovering May 2026 shows 92.9%, 20 working days, holiday Fri 01 May.

**Proof by hand (calculator):** (7,551 + 0.5 × 41) ÷ 8,151 = 7,571.5 ÷ 8,151 = **0.92890 → 92.9%** ✅
(same result from the raw CSV in Python: 0.928904).

**Self-check, in plain words**
* *Reconciliation:* adding up our numbers and checking they equal an agreed reference total, then explaining every
  difference. Payroll: our 18 monthly totals equal the answer key once 4 bad lines (2 duplicates, 2 unknown people)
  are left out.
* *Variance:* how far the actual is from the plan. We use actual − budget, so +₹5.45 L for Engineering means it
  spent ₹5.45 lakh more than planned this financial year.
