# Task 13 - Department table vs the reference summary

**Join order:** headcount is the spine (one row per department and month). Payroll, attendance, leave and tasks are each summed to that grain first, then LEFT JOINed on month and department, so no row can multiply. `tests/test_phase3.py` proves 198 rows (11 x 18) and equal totals before and after the join.

**Result: 13 of 17 columns match the reference on every department-month; 4 explained, 0 unexplained.** Written by `python -m pipeline.reconcile_dept`.

| Column | Rows compared | Rows matching | Rows different | Our total | Reference total | Status |
|---|---:|---:|---:|---:|---:|---|
| employer_cost | 198 | 198 | 0 | 861,586,392.42 | 861,586,392.42 | MATCH |
| gross_pay | 198 | 198 | 0 | 849,626,960.27 | 849,626,960.27 | MATCH |
| overtime_pay | 198 | 198 | 0 | 3,024,619.28 | 3,024,619.28 | MATCH |
| employees_paid | 198 | 198 | 0 | 7,340.00 | 7,340.00 | MATCH |
| overtime_hours | 198 | 198 | 0 | 9,814.00 | 9,814.00 | MATCH |
| late_arrivals | 198 | 198 | 0 | 9,632.00 | 9,632.00 | MATCH |
| attendance_rate | 198 | 198 | 0 | 185.50 | 185.50 | MATCH |
| headcount_end | 198 | 198 | 0 | 7,253.00 | 7,253.00 | MATCH |
| hires | 198 | 198 | 0 | 151.00 | 151.00 | MATCH |
| exits | 198 | 198 | 0 | 87.00 | 87.00 | MATCH |
| attrition_rate_monthly_pct | 198 | 198 | 0 | 203.40 | 203.38 | MATCH |
| tasks | 198 | 179 | 19 | 27,950.00 | 27,970.00 | EXPLAINED |
| tasks_done | 198 | 179 | 19 | 24,119.00 | 24,139.00 | EXPLAINED |
| story_points_done | 198 | 179 | 19 | 82,594.00 | 82,668.00 | EXPLAINED |
| task_completion_rate_pct | 198 | 185 | 13 | 13,858.71 | 13,860.40 | EXPLAINED |
| cost_per_head | 198 | 198 | 0 | 29,893,725.85 | 29,893,725.86 | MATCH |
| overtime_share_pct | 198 | 198 | 0 | 139.33 | 139.36 | MATCH |

## Differences that remain

| Column | Month | Department | Ours | Reference | Difference | Why |
|---|---|---|---:|---:|---:|---|
| story_points_done | May 2025 | Operations & IT | 303.0 | 308.0 | -5.0 | Reference still counts 1 quarantined task(s), 5 points |
| story_points_done | Jun 2025 | Engineering | 2360.0 | 2363.0 | -3.0 | Reference still counts 1 quarantined task(s), 3 points |
| story_points_done | Jun 2025 | Data & AI | 911.0 | 924.0 | -13.0 | Reference still counts 1 quarantined task(s), 13 points |
| story_points_done | Jul 2025 | Finance & Accounts | 213.0 | 215.0 | -2.0 | Reference still counts 1 quarantined task(s), 2 points |
| story_points_done | Aug 2025 | Data & AI | 582.0 | 587.0 | -5.0 | Reference still counts 1 quarantined task(s), 5 points |
| story_points_done | Sep 2025 | Operations & IT | 379.0 | 382.0 | -3.0 | Reference still counts 1 quarantined task(s), 3 points |
| story_points_done | Oct 2025 | Data & AI | 568.0 | 570.0 | -2.0 | Reference still counts 1 quarantined task(s), 2 points |
| story_points_done | Dec 2025 | Customer Support | 654.0 | 657.0 | -3.0 | Reference still counts 1 quarantined task(s), 3 points |
| story_points_done | Feb 2026 | Engineering | 1812.0 | 1815.0 | -3.0 | Reference still counts 1 quarantined task(s), 3 points |
| story_points_done | Feb 2026 | Data & AI | 455.0 | 457.0 | -2.0 | Reference still counts 1 quarantined task(s), 2 points |
| story_points_done | Feb 2026 | Sales | 470.0 | 475.0 | -5.0 | Reference still counts 1 quarantined task(s), 5 points |
| story_points_done | Feb 2026 | Customer Support | 496.0 | 504.0 | -8.0 | Reference still counts 1 quarantined task(s), 8 points |
| story_points_done | Mar 2026 | Engineering | 1832.0 | 1837.0 | -5.0 | Reference still counts 1 quarantined task(s), 5 points |
| story_points_done | Apr 2026 | Customer Support | 655.0 | 658.0 | -3.0 | Reference still counts 1 quarantined task(s), 3 points |
| story_points_done | Jun 2026 | Human Resources | 297.0 | 299.0 | -2.0 | Reference still counts 1 quarantined task(s), 2 points |
| story_points_done | Jun 2026 | Engineering | 2926.0 | 2929.0 | -3.0 | Reference still counts 1 quarantined task(s), 3 points |
| story_points_done | Jul 2026 | Marketing | 164.0 | 165.0 | -1.0 | Reference still counts 1 quarantined task(s), 1 points |
| story_points_done | Aug 2026 | Data & AI | 542.0 | 545.0 | -3.0 | Reference still counts 1 quarantined task(s), 3 points |
| story_points_done | Aug 2026 | Finance & Accounts | 196.0 | 199.0 | -3.0 | Reference still counts 2 quarantined task(s), 3 points |
| task_completion_rate_pct | May 2025 | Operations & IT | 80.0 | 80.2 | -0.20000000000000284 | Reference still counts 1 quarantined task(s), 5 points |
| task_completion_rate_pct | Jun 2025 | Data & AI | 90.44585987261146 | 90.5 | -0.054140127388535575 | Reference still counts 1 quarantined task(s), 13 points |
| task_completion_rate_pct | Jul 2025 | Finance & Accounts | 86.11111111111111 | 86.3 | -0.1888888888888829 | Reference still counts 1 quarantined task(s), 2 points |
| task_completion_rate_pct | Aug 2025 | Data & AI | 88.82978723404256 | 88.9 | -0.07021276595745007 | Reference still counts 1 quarantined task(s), 5 points |
| task_completion_rate_pct | Sep 2025 | Operations & IT | 75.1937984496124 | 75.4 | -0.20620155038760402 | Reference still counts 1 quarantined task(s), 3 points |
| task_completion_rate_pct | Feb 2026 | Data & AI | 83.52941176470588 | 83.6 | -0.07058823529411029 | Reference still counts 1 quarantined task(s), 2 points |
| task_completion_rate_pct | Feb 2026 | Sales | 81.52173913043478 | 81.6 | -0.07826086956521294 | Reference still counts 1 quarantined task(s), 5 points |
| task_completion_rate_pct | Feb 2026 | Customer Support | 77.71739130434783 | 77.8 | -0.08260869565216922 | Reference still counts 1 quarantined task(s), 8 points |
| task_completion_rate_pct | Apr 2026 | Customer Support | 81.41592920353982 | 81.5 | -0.0840707964601819 | Reference still counts 1 quarantined task(s), 3 points |
| task_completion_rate_pct | Jun 2026 | Human Resources | 88.23529411764706 | 88.3 | -0.06470588235293917 | Reference still counts 1 quarantined task(s), 2 points |
| task_completion_rate_pct | Jul 2026 | Marketing | 84.48275862068965 | 84.7 | -0.2172413793103516 | Reference still counts 1 quarantined task(s), 1 points |
| task_completion_rate_pct | Aug 2026 | Data & AI | 90.0 | 90.1 | -0.09999999999999432 | Reference still counts 1 quarantined task(s), 3 points |
| task_completion_rate_pct | Aug 2026 | Finance & Accounts | 89.0625 | 89.4 | -0.3375000000000057 | Reference still counts 2 quarantined task(s), 3 points |
| tasks | May 2025 | Operations & IT | 105.0 | 106.0 | -1.0 | Reference still counts 1 quarantined task(s), 5 points |
| tasks | Jun 2025 | Engineering | 830.0 | 831.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks | Jun 2025 | Data & AI | 314.0 | 315.0 | -1.0 | Reference still counts 1 quarantined task(s), 13 points |
| tasks | Jul 2025 | Finance & Accounts | 72.0 | 73.0 | -1.0 | Reference still counts 1 quarantined task(s), 2 points |
| tasks | Aug 2025 | Data & AI | 188.0 | 189.0 | -1.0 | Reference still counts 1 quarantined task(s), 5 points |
| tasks | Sep 2025 | Operations & IT | 129.0 | 130.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks | Oct 2025 | Data & AI | 183.0 | 184.0 | -1.0 | Reference still counts 1 quarantined task(s), 2 points |
| tasks | Dec 2025 | Customer Support | 251.0 | 252.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks | Feb 2026 | Engineering | 583.0 | 584.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks | Feb 2026 | Data & AI | 170.0 | 171.0 | -1.0 | Reference still counts 1 quarantined task(s), 2 points |
| tasks | Feb 2026 | Sales | 184.0 | 185.0 | -1.0 | Reference still counts 1 quarantined task(s), 5 points |
| tasks | Feb 2026 | Customer Support | 184.0 | 185.0 | -1.0 | Reference still counts 1 quarantined task(s), 8 points |
| tasks | Mar 2026 | Engineering | 634.0 | 635.0 | -1.0 | Reference still counts 1 quarantined task(s), 5 points |
| tasks | Apr 2026 | Customer Support | 226.0 | 227.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks | Jun 2026 | Engineering | 936.0 | 937.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks | Jun 2026 | Human Resources | 102.0 | 103.0 | -1.0 | Reference still counts 1 quarantined task(s), 2 points |
| tasks | Jul 2026 | Marketing | 58.0 | 59.0 | -1.0 | Reference still counts 1 quarantined task(s), 1 points |
| tasks | Aug 2026 | Finance & Accounts | 64.0 | 66.0 | -2.0 | Reference still counts 2 quarantined task(s), 3 points |
| tasks | Aug 2026 | Data & AI | 190.0 | 191.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks_done | May 2025 | Operations & IT | 84.0 | 85.0 | -1.0 | Reference still counts 1 quarantined task(s), 5 points |
| tasks_done | Jun 2025 | Data & AI | 284.0 | 285.0 | -1.0 | Reference still counts 1 quarantined task(s), 13 points |
| tasks_done | Jun 2025 | Engineering | 724.0 | 725.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks_done | Jul 2025 | Finance & Accounts | 62.0 | 63.0 | -1.0 | Reference still counts 1 quarantined task(s), 2 points |
| tasks_done | Aug 2025 | Data & AI | 167.0 | 168.0 | -1.0 | Reference still counts 1 quarantined task(s), 5 points |
| tasks_done | Sep 2025 | Operations & IT | 97.0 | 98.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks_done | Oct 2025 | Data & AI | 163.0 | 164.0 | -1.0 | Reference still counts 1 quarantined task(s), 2 points |
| tasks_done | Dec 2025 | Customer Support | 205.0 | 206.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks_done | Feb 2026 | Sales | 150.0 | 151.0 | -1.0 | Reference still counts 1 quarantined task(s), 5 points |
| tasks_done | Feb 2026 | Engineering | 506.0 | 507.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks_done | Feb 2026 | Data & AI | 142.0 | 143.0 | -1.0 | Reference still counts 1 quarantined task(s), 2 points |
| tasks_done | Feb 2026 | Customer Support | 143.0 | 144.0 | -1.0 | Reference still counts 1 quarantined task(s), 8 points |
| tasks_done | Mar 2026 | Engineering | 558.0 | 559.0 | -1.0 | Reference still counts 1 quarantined task(s), 5 points |
| tasks_done | Apr 2026 | Customer Support | 184.0 | 185.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks_done | Jun 2026 | Engineering | 838.0 | 839.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks_done | Jun 2026 | Human Resources | 90.0 | 91.0 | -1.0 | Reference still counts 1 quarantined task(s), 2 points |
| tasks_done | Jul 2026 | Marketing | 49.0 | 50.0 | -1.0 | Reference still counts 1 quarantined task(s), 1 points |
| tasks_done | Aug 2026 | Data & AI | 171.0 | 172.0 | -1.0 | Reference still counts 1 quarantined task(s), 3 points |
| tasks_done | Aug 2026 | Finance & Accounts | 57.0 | 59.0 | -2.0 | Reference still counts 2 quarantined task(s), 3 points |
