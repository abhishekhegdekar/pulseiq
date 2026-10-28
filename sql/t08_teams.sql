-- =====================================================================================
-- Task 8 (PQ-08) - Team productivity: 16 teams x 38 sprints
--
-- RULES (also printed on the page)
--   Planned      every task in the sprint except Cancelled ones
--   Cancelled    left out of planned, of "done" and of velocity: a cancelled task was a decision to
--                stop, not a failure to deliver. Counted and shown on its own so it cannot hide work.
--   Velocity     story points of Done tasks in the sprint (M24). Context, not a score: points are
--                estimated differently by each team, so velocity is compared within a team over time.
--   Completion   Done / Planned (M22)
--   On-time      Done on or before the sprint end / Done (M23)
--   Cycle time   completed date - started date, Done tasks only (M25). The 12 tasks with completion
--                before start and 8 Done tasks with no date were quarantined in Task 1 (not counted).
--   Blocked      tasks whose status is Blocked at the data cut-off (30 Sep 2026), share of planned
--   Reopened     tasks reopened at least once, share of planned; reopen events = sum of reopened_count
--   Status is a snapshot at the cut-off: an old sprint can still show Blocked or In Progress work.
-- =====================================================================================

CREATE OR REPLACE VIEW metrics.t08_team_sprint AS
WITH x AS (
    SELECT t.team_id, t.sprint_id,
           COUNT(*)                                                        AS all_tasks,
           COUNT(*) FILTER (t.status <> 'Cancelled')                       AS planned_tasks,
           COUNT(*) FILTER (t.status = 'Done')                             AS done_tasks,
           COUNT(*) FILTER (t.status = 'Cancelled')                        AS cancelled_tasks,
           COUNT(*) FILTER (t.status = 'In Progress')                      AS in_progress_tasks,
           COUNT(*) FILTER (t.status = 'To Do')                            AS to_do_tasks,
           COUNT(*) FILTER (t.status = 'Blocked')                          AS blocked_tasks,
           COUNT(*) FILTER (t.status <> 'Cancelled' AND t.reopened_count > 0) AS reopened_tasks,
           COALESCE(SUM(t.reopened_count) FILTER (t.status <> 'Cancelled'), 0) AS reopen_events,
           COUNT(*) FILTER (t.status = 'Done' AND t.completed_on_time = 'Y') AS on_time_tasks,
           COUNT(*) FILTER (t.is_overdue_at_cutoff = 'Y')                  AS overdue_tasks,
           COALESCE(SUM(t.story_points) FILTER (t.status = 'Done'), 0)     AS story_points_done,
           COALESCE(SUM(t.story_points) FILTER (t.status <> 'Cancelled'), 0) AS story_points_planned,
           SUM(t.completed_date - t.started_date) FILTER (t.status = 'Done') AS cycle_days_total
    FROM clean.fact_task t GROUP BY 1, 2)
SELECT x.team_id, tm.team_name, tm.department_id, d.department_name, tm.active_members,
       x.sprint_id, s.sprint_name, CAST(regexp_extract(x.sprint_id, '\d+') AS INTEGER) AS sprint_no,
       s.start_date AS sprint_start_date, s.end_date AS sprint_end_date, s.working_days,
       x.* EXCLUDE (team_id, sprint_id),
       ROUND(100.0 * x.done_tasks / NULLIF(x.planned_tasks, 0), 2)        AS completion_rate_pct,   -- M22
       ROUND(100.0 * x.on_time_tasks / NULLIF(x.done_tasks, 0), 2)        AS on_time_rate_pct,      -- M23
       x.story_points_done                                                 AS velocity_points,       -- M24
       ROUND(x.cycle_days_total / NULLIF(x.done_tasks, 0), 2)             AS avg_cycle_time_days,   -- M25
       ROUND(x.story_points_done / NULLIF(tm.active_members, 0), 2)       AS velocity_per_member,
       ROUND(100.0 * x.blocked_tasks / NULLIF(x.planned_tasks, 0), 2)     AS blocked_share_pct,
       ROUND(100.0 * x.reopened_tasks / NULLIF(x.planned_tasks, 0), 2)    AS reopened_share_pct,
       x.planned_tasks AS group_size, g.min_group_size
FROM x
JOIN wh.dim_team tm USING (team_id)
JOIN wh.dim_department d ON d.department_id = tm.department_id
JOIN wh.dim_sprint s USING (sprint_id)
CROSS JOIN (SELECT min_group_size FROM metrics.metric_min_group WHERE metric_id = 'M22') g
WHERE x.planned_tasks >= g.min_group_size;
