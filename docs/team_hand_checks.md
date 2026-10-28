# Two teams verified by hand (Task 8)

Ingredients printed by `python -m tests.hand_checks_teams` straight from `03_Data/csv/fact_task.csv`
(the 20 quarantined rows removed with the same rule as the pipeline), then redone on a calculator.
Cancelled tasks are left out of *planned* (see the rules on the Team productivity page).

| Team, period | Ingredients | Completion = done ÷ planned | On-time = on time ÷ done | Velocity | Cycle time = days ÷ done | View equal? |
|---|---|---|---|---|---|---|
| T04 QA Automation, SP-38 | 66 tasks − 1 cancelled = 65 planned; 59 done; 56 on time; 227 pts; 266 cycle days | 59 ÷ 65 = **90.77%** | 56 ÷ 59 = **94.92%** | **227** | 266 ÷ 59 = **4.51** | ✅ |
| T04 QA Automation, 38 sprints | 1,951 − 63 = 1,888 planned; 1,821 done; 1,712 on time; 6,339 pts; 8,579 days | **96.45%** | **94.01%** | 6,339 ÷ 38 = **166.8** / sprint | **4.71** | ✅ |
| T15 Internal IT, SP-38 | 44 tasks, 0 cancelled = 44 planned; 37 done; 36 on time; 161 pts; 178 days | 37 ÷ 44 = **84.09%** | 36 ÷ 37 = **97.30%** | **161** | 178 ÷ 37 = **4.81** | ✅ |
| T15 Internal IT, 38 sprints | 2,044 − 61 = 1,983 planned; 1,590 done; 1,471 on time; 5,458 pts; 7,642 days | **80.18%** | **92.52%** | 5,458 ÷ 38 = **143.6** / sprint | **4.81** | ✅ |

Also checked: blocked % (T04 SP-38 2 ÷ 65 = 3.08%, T15 all 111 ÷ 1,983 = 5.60%) and reopened %.
**24 of 24 numbers equal `metrics.t08_team_sprint`.**
