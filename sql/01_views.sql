-- Core analytical views on top of the raw tables (shots, frames, joints, shot_events).
-- Run by src/creasegis/warehouse.py after the raw tables are loaded.

-- Goalie body centre (MID_HIP) per frame, with frame-to-frame speed.
CREATE OR REPLACE VIEW goalie_center AS
WITH hip AS (
    SELECT j.shot_id, j.frame, f.t, j.x, j.y, j.z
    FROM joints j
    JOIN frames f USING (shot_id, frame)
    WHERE j.joint = 'MID_HIP'
)
SELECT
    shot_id, frame, t, x, y, z,
    sqrt(power(x - lag(x) OVER w, 2) + power(y - lag(y) OVER w, 2))
        / nullif(t - lag(t) OVER w, 0) AS planar_speed_fps
FROM hip
WINDOW w AS (PARTITION BY shot_id ORDER BY frame);

-- Simple stance descriptors per frame: knee width, ankle width, hip height.
CREATE OR REPLACE VIEW goalie_stance AS
SELECT
    shot_id, frame,
    sqrt(power(max(x) FILTER (joint = 'LEFT_ANKLE') - max(x) FILTER (joint = 'RIGHT_ANKLE'), 2)
       + power(max(y) FILTER (joint = 'LEFT_ANKLE') - max(y) FILTER (joint = 'RIGHT_ANKLE'), 2)) AS ankle_width_ft,
    sqrt(power(max(x) FILTER (joint = 'LEFT_KNEE') - max(x) FILTER (joint = 'RIGHT_KNEE'), 2)
       + power(max(y) FILTER (joint = 'LEFT_KNEE') - max(y) FILTER (joint = 'RIGHT_KNEE'), 2)) AS knee_width_ft,
    max(z) FILTER (joint = 'MID_HIP') AS hip_height_ft,
    max(z) FILTER (joint = 'NECK')    AS neck_height_ft
FROM joints
GROUP BY shot_id, frame;

-- Goalie state at the moment of release: one row per detected shot.
CREATE OR REPLACE VIEW release_snapshot AS
SELECT
    e.*,
    s.shot_seq,
    c.x AS goalie_x, c.y AS goalie_y, c.z AS goalie_hip_z,
    st.ankle_width_ft, st.knee_width_ft, st.hip_height_ft,
    -- distance from shooter to net centre and shot angle off the centre line
    sqrt(power(89 - e.release_x, 2) + power(e.release_y, 2)) AS shot_distance_ft,
    degrees(atan2(abs(e.release_y), 89 - e.release_x))      AS shot_angle_deg,
    CASE WHEN e.release_y < 0 THEN 'right' ELSE 'left' END    AS shooter_side,
    e.goal_t - e.release_t                                   AS flight_time_s
FROM shot_events e
JOIN shots s          USING (shot_id)
JOIN goalie_center c  ON c.shot_id = e.shot_id AND c.frame = e.release_frame
JOIN goalie_stance st ON st.shot_id = e.shot_id AND st.frame = e.release_frame;

-- Segment lengths per frame: anatomically fixed, so drift in these is a
-- tracking-quality signal, not a movement change (used for the fatigue check).
CREATE OR REPLACE VIEW segment_lengths AS
WITH p AS (
    SELECT shot_id, frame, joint, x, y, z FROM joints
)
SELECT a.shot_id, a.frame, seg.name AS segment,
       sqrt(power(a.x - b.x, 2) + power(a.y - b.y, 2) + power(a.z - b.z, 2)) AS length_ft
FROM (VALUES
        ('left_thigh',  'LEFT_HIP',  'LEFT_KNEE'),
        ('right_thigh', 'RIGHT_HIP', 'RIGHT_KNEE'),
        ('left_shin',   'LEFT_KNEE', 'LEFT_ANKLE'),
        ('right_shin',  'RIGHT_KNEE','RIGHT_ANKLE'),
        ('left_upper_arm',  'LEFT_SHOULDER',  'LEFT_ELBOW'),
        ('right_upper_arm', 'RIGHT_SHOULDER', 'RIGHT_ELBOW')
     ) AS seg(name, j1, j2)
JOIN p a ON a.joint = seg.j1
JOIN p b ON b.shot_id = a.shot_id AND b.frame = a.frame AND b.joint = seg.j2;
