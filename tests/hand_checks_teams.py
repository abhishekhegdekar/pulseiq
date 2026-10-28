"""Task 8 - verify two teams by hand, straight from the raw CSV export (not from the warehouse or the views).

Prints the ingredients for team T04 (QA Automation) and T15 (Internal IT), sprint SP-38 and all 38 sprints,
so each number can be redone on a calculator, then compares with metrics.t08_team_sprint.

Run from the repository folder (after run_pipeline.py):   python -m tests.hand_checks_teams
"""
import sys

import duckdb
import pandas as pd

from pipeline.config import CSV_DIR, DB_PATH

# the 20 rows Task 1 quarantined (12 completed before started, 8 Done without a date) - same rule as the pipeline
raw = pd.read_csv(CSV_DIR / "fact_task.csv", parse_dates=["started_date", "completed_date"])
bad = (raw.completed_date < raw.started_date) | ((raw.status == "Done") & raw.completed_date.isna())
tasks = raw[~bad]


def by_hand(team, sprint=None):
    t = tasks[(tasks.team_id == team) & ((tasks.sprint_id == sprint) if sprint else True)]
    planned = t[t.status != "Cancelled"]
    done = t[t.status == "Done"]
    return dict(
        tasks=len(t), cancelled=int((t.status == "Cancelled").sum()), planned=len(planned), done=len(done),
        on_time=int((done.completed_on_time == "Y").sum()), points=int(done.story_points.sum()),
        cycle_days=float((done.completed_date - done.started_date).dt.days.sum()),
        blocked=int((t.status == "Blocked").sum()), reopened=int((planned.reopened_count > 0).sum()),
    )


def main() -> int:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    ok = total = 0
    rows = []
    for team in ("T04", "T15"):
        for sprint in ("SP-38", None):
            h = by_hand(team, sprint)
            where = "sprint_id = ?" if sprint else "TRUE"
            v = con.execute(f"""SELECT SUM(planned_tasks), SUM(done_tasks), SUM(on_time_tasks), SUM(velocity_points),
                                       SUM(cycle_days_total), SUM(blocked_tasks), SUM(reopened_tasks),
                                       ANY_VALUE(completion_rate_pct), ANY_VALUE(avg_cycle_time_days)
                                FROM metrics.t08_team_sprint WHERE team_id = ? AND {where}""",
                            [team] + ([sprint] if sprint else [])).fetchone()
            label = f"{team} {sprint or 'all 38 sprints'}"
            hand = {
                "completion %": round(100 * h["done"] / h["planned"], 2),
                "on-time %": round(100 * h["on_time"] / h["done"], 2),
                "velocity (points)": h["points"] if sprint else round(h["points"] / 38, 1),
                "avg cycle time (days)": round(h["cycle_days"] / h["done"], 2),
                "blocked %": round(100 * h["blocked"] / h["planned"], 2),
                "reopened %": round(100 * h["reopened"] / h["planned"], 2),
            }
            view = {
                "completion %": round(100 * v[1] / v[0], 2),
                "on-time %": round(100 * v[2] / v[1], 2),
                "velocity (points)": int(v[3]) if sprint else round(v[3] / 38, 1),
                "avg cycle time (days)": round(v[4] / v[1], 2),
                "blocked %": round(100 * v[5] / v[0], 2),
                "reopened %": round(100 * v[6] / v[0], 2),
            }
            print(f"\n{label}: {h['tasks']} tasks, {h['cancelled']} cancelled -> planned {h['planned']}, done {h['done']}, "
                  f"on time {h['on_time']}, points {h['points']}, cycle days {h['cycle_days']:.0f}, "
                  f"blocked {h['blocked']}, reopened {h['reopened']}")
            for k in hand:
                same = abs(hand[k] - view[k]) < 0.011
                ok += same
                total += 1
                rows.append((label, k, hand[k], view[k], "yes" if same else "NO"))
                print(f"   {k:<24} by hand {hand[k]:>8}   view {view[k]:>8}   {'equal' if same else 'DIFFERENT'}")
    print(f"\n{ok} of {total} hand-checked numbers equal the view.")
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
