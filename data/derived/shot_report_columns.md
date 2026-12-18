# shot_report.csv columns

One row per detected shot (73 of the 81 clips; the other 8 have no clean release). Built by `PYTHONPATH=src python -m creasegis.coach_report`. Units: feet, seconds, degrees, square inches (in²). The net mouth is 6 x 4 ft = 3,456 in², so 1% of the net = 34.56 in².

Sides follow the existing tables: `shooter_side` is from the shooter's point of view (`right` means release_y < 0). For this goalie, right-side shooters are on his glove side. We infer a left-hand glove because his left wrist is held higher than his right on 90% of reps (median 2.8 in), and that is also the most common setup.

## Shot and release

| Column | Unit | Meaning |
|---|---|---|
| shot_id | | Participant and shot number, e.g. P0001_S0003 |
| shot_seq | | Order in the session (1-81) |
| release_frame, release_t | frame, s | Frame and clip time when the puck leaves the stick (events.py) |
| release_x, release_y | ft | Release point. Goal line at x = 89, net centre at y = 0 |
| shooter_side | | `left` or `right` from the shooter's view |
| goalie_side | | `glove` or `blocker`: the side of the goalie the shot comes from |
| rink_zone | | `inner slot` (inside 26 ft, abs(y) < 10), `wide` (inside 26 ft, abs(y) >= 10), `outer` (26 ft and out) |
| shot_distance_ft, shot_angle_deg | ft, deg | Distance to net centre and angle off the centre line |
| speed_fps | ft/s | Shot speed along the fitted shot line |
| on_net | | Shot line passes inside the posts and under the bar |
| goal_y, goal_z | ft | Where the shot line crosses the goal line |
| target_exposed | | The crossing point was in open net at release (viewshed.py) |

## Positioning Gap (positioning.py)

The ghost is his own release pose moved onto the puck-to-net-centre line, turned square to the puck and set at his usual depth for that look.

| Column | Unit | Meaning |
|---|---|---|
| exposed_actual_pct | % | Net the shooter can see at release (same as exposed_net_pct in viewshed_release.csv) |
| exposed_ideal_pct | % | Net the shooter could see past the ghost |
| gap_pct | % | Positioning Gap = exposed_actual_pct - exposed_ideal_pct. Positive = net given away by position |
| gap_in2 | in² | Same gap in square inches |
| gap_angle_pct, gap_square_pct, gap_depth_pct | % | Shapley split of gap_pct. The three always add up to gap_pct. Negative = that part of his position covers more than the ghost would |
| gap_near_low_in2, gap_near_high_in2, gap_far_low_in2, gap_far_high_in2 | in² | Where on the net the gap opens, by quadrant from the shooter's view. Near = the shooter's side (short side). High/low split at 2 ft. The four add up to gap_in2 |
| angle_off_deg | deg | How far off the puck line his hips are, as an angle at the puck. 1 deg is about 4 in of hip position for a typical shot |
| angle_offset_short_ft | ft | Signed distance of his hips from the puck line. + = toward the short-side post, - = toward the far post |
| square_off_deg | deg | Signed angle between his shoulder-line facing and the direction to the puck (counter-clockwise +) |
| depth_line_ft | ft | Hip depth measured along the puck line from the centre of the goal line |
| ideal_depth_ft | ft | His usual depth for this shot distance and angle (OLS fit on the session); the ghost's depth |
| depth_error_ft | ft | depth_line_ft - ideal_depth_ft. + = further out than usual |
| crease_top_ft | ft | Deepest hip depth on this line that keeps both skates in the crease |

## Beat the Pass (beat_the_pass.py)

| Column | Unit | Meaning |
|---|---|---|
| pass_t_s | s | Clip time the puck first moves faster than 10 ft/s (the clips start at the pass, so this is about 0) |
| pass_time_s | s | Pass start to reception |
| hold_time_s | s | Reception to release |
| one_timer | | Released within 0.1 s of reception |
| pass_lateral_ft | ft | How far across (in y) the puck travels from the corner to the release point |
| wide_pass | | pass_lateral_ft >= 15 ft (a pass out to the middle of the slot) |
| pass_angle_change_deg | deg | Change in the puck's bearing from net centre, corner to release point |
| set_t_s | s | Clip time he became set for good (hips under 3 ft/s and within 1 deg of the puck line until release). Empty when he was not set at release |
| btp_margin_s | s | Beat-the-Pass margin = release time - set time. Negative = not set at release; the value is minus the time after release until he got set, capped at the puck's arrival time |
| set_at_release | | btp_margin_s > 0 |
| set_before_reception | | Set before the puck reached the shooter (he beat the pass itself) |
| not_set_reason | | `set`, `still moving` (hips at 3 ft/s or more at release) or `off angle` |
| hip_speed_release_fps | ft/s | Hip speed in the horizontal plane at release |
| hip_path_ft, hip_straight_ft | ft | Hip path length from pass start to release, and the straight-line distance |
| move_efficiency | 0-1 | hip_straight_ft / hip_path_ft. 1 = a perfectly direct move |
| n_pushes, move_pattern | | Hip-speed peaks above 3 ft/s between pass and release: `no push`, `one push`, `multiple pushes` |
| first_push_s | s | Time from pass start until his hips first reach 3 ft/s (empty if they never do) |
| peak_hip_speed_fps | ft/s | Fastest hip speed between pass and release |

## Threat and saveability

| Column | Unit | Meaning |
|---|---|---|
| arrival_time_s | s | Puck travel time from release to his hips' plane (reachability.py) |
| required_move_ft | ft | Distance from his hips to where the shot is going, seen along the shot line (crossing point clipped to the net mouth) |
| shot_threat | 0-100 | Session percentile of the mean of three percentiles: less arrival time, more required movement, bigger pass angle change. 50 = a typical look in this session |
| reaction_margin_s | s | Physics check from reachability.py: arrival time minus the time his fastest part needs to reach the puck. Negative = could not get there |
| saving_part | | Body part with the best chance (reachability.py) |
| readiness | 0-100 | Set-at-Release Readiness from readiness.py (50 = his median rep) |

## Hot spots (Gi*, see hotspots_v2.csv for z-scores and p-values)

| Column | Meaning |
|---|---|
| gap_in2_cluster | `hot` = shot is in a significant cluster of large Positioning Gaps, `cold` = cluster of small ones, `ns` = neither |
| late_s_cluster | Same for lateness, late_s = -min(btp_margin_s, 0.5 s) |
| shot_threat_cluster | Same for Shot Threat |
