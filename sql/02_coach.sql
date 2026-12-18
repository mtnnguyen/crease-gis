-- Coach views on the per-shot results (shot_report, loaded by warehouse.add_derived
-- once coach_report.py has run). The scouting report takes its clip lists from these.

-- How each rep ended: set before the release, still moving, or stopped off the angle line.
CREATE OR REPLACE VIEW rep_outcome AS
SELECT
    shot_id, goalie_side, rink_zone, shot_distance_ft, pass_lateral_ft, wide_pass, one_timer,
    btp_margin_s, angle_off_deg,
    -angle_offset_short_ft * 12      AS past_line_far_in,   -- + = past the line toward the far post
    depth_error_ft, gap_in2,
    gap_angle_pct / 100 * 3456      AS angle_in2,
    gap_depth_pct / 100 * 3456      AS depth_in2,
    not_set_reason                   AS outcome
FROM shot_report;

-- Set rate and how the misses happen, by pass width.
CREATE OR REPLACE VIEW pass_summary AS
SELECT
    CASE WHEN wide_pass THEN '15+ ft across' ELSE 'under 15 ft' END        AS pass,
    count(*)                                                              AS reps,
    avg(CASE WHEN outcome = 'set' THEN 1.0 ELSE 0.0 END)                  AS set_rate,
    count(*) FILTER (outcome = 'still moving')                            AS still_moving,
    count(*) FILTER (outcome = 'off angle')                               AS off_angle,
    count(*) FILTER (outcome = 'off angle' AND past_line_far_in > 0)      AS off_angle_far_post
FROM rep_outcome
GROUP BY 1
ORDER BY 1;

-- Clips to review, worst first.

-- Long pass, still sliding when the puck left the stick.
CREATE OR REPLACE VIEW clips_still_moving AS
SELECT shot_id, goalie_side, rink_zone, gap_in2
FROM rep_outcome
WHERE wide_pass AND outcome = 'still moving'
ORDER BY gap_in2 DESC;

-- Stopped, but past the angle line toward the far post.
CREATE OR REPLACE VIEW clips_over_slide AS
SELECT shot_id, goalie_side, rink_zone, angle_off_deg, past_line_far_in
FROM rep_outcome
WHERE outcome = 'off angle' AND past_line_far_in > 0
ORDER BY angle_off_deg DESC;

-- Blocker side, deeper than his usual spot for that look, by the net it cost.
CREATE OR REPLACE VIEW clips_blocker_deep AS
SELECT shot_id, rink_zone, depth_error_ft * 12 AS deeper_than_usual_in, depth_in2
FROM rep_outcome
WHERE goalie_side = 'blocker' AND depth_error_ft < 0
ORDER BY depth_in2 DESC;

-- Depth against his own usual spot, by side.
CREATE OR REPLACE VIEW side_depth AS
SELECT goalie_side, count(*) AS reps, avg(depth_error_ft) * 12 AS vs_usual_in, avg(depth_in2) AS depth_cost_in2
FROM rep_outcome
GROUP BY 1;
