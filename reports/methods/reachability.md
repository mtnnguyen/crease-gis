# Reachability isochrones, Reaction Margin and Shot Difficulty

Code: `src/creasegis/reachability.py` (model), `src/creasegis/reachability_report.py` (figures + numbers).
Run: `PYTHONPATH=src python -m creasegis.reachability_report`. Outputs go to `data/derived/reachability.csv`, `data/derived/capability_curves.csv` and `reports/figures/reach_*.png`.

## The idea in one paragraph
A GIS isochrone map shows how far you can get from a point in 10, 20 or 30 minutes. We draw the same map for the goalie, measured in tenths of a second, on the **save plane**: a vertical plane through his hips at the moment of release. For each shot we ask whether, by the time the puck reaches that plane, any part of him (glove, blocker, either pad, torso) could have got to the spot where the puck crosses it. The time left over is the **Reaction Margin**. A negative margin means he could not have got there from where he was standing at release.

## How capability was measured (from his own data, not textbook numbers)
1. **Cleaning.** Any keypoint more than 0.5 ft from its 7-frame rolling median is treated as a tracking glitch and interpolated.
2. **Movement after release.** For all 73 detected shots we track how far the hips (body), wrists (hands) and ankles (feet) move in the y-z plane over the 0.6 s after release. At each instant we take the **90th percentile across shots**. The idea is "what he does when he really has to move". The median is mostly shots aimed at him, where he barely needs to move.
3. **Curve.** We fit d(t) = 0 until a reaction delay τ, then a start speed v0 plus acceleration up to a top speed vmax. The fit uses 0 to 0.30 s, the window when pucks are still in flight; after that the envelope flattens because the save is already made. The data chose τ ≈ 0 and acceleration ≈ 0, so his typical-effort reach is effectively a **constant speed from the moment of release**: body 2.8 ft/s, hands 3.4 ft/s, feet 2.5 ft/s. Why no delay? Release is detected from the puck, and he reads the shooter's wind-up before that, so he is already moving.
4. **Max-effort curve.** His fastest movements anywhere in a sequence, including the hard lateral pushes while the puck goes out from the corner, give a top speed and acceleration. We take the 90th percentile of per-sequence peaks: body 6.4 ft/s at 62 ft/s², hands 9.0 ft/s at 90 ft/s², feet 12.8 ft/s at 133 ft/s². This is a ceiling: what he has shown he *can* do.

## Geometry (the GIS part)
- Body parts are projected onto the save plane **along the shot's own direction**, so the map shows the goalie the way the puck sees him. The goal mouth is projected the same way.
- Each part's footprint is a buffered shape. The glove is a 0.50 ft circle around the left wrist. The blocker is 0.45 ft around the right wrist. Each pad is a knee-to-ankle-to-ice line buffered by 0.45 ft. The torso is the hull of the shoulders, hips, neck and nose buffered by 0.35 ft. We add the puck's radius (0.125 ft). We assume a regular-catch goalie (glove on the left hand).
- **Isochrone at time t** = union over parts of (footprint buffered by d_part(t)), built with shapely `buffer` + `unary_union`.

## Formulas
- Arrival time T = time for the fitted straight shot line to reach the plane.
- Time needed for part k: t_k = d_k⁻¹(distance from footprint k to the crossing point). This is 0 if the puck already hits the footprint.
- **Reaction Margin RM = T − min_k t_k.** The part with the smallest t_k is the saving part. Required speed = distance ÷ T.
- **Shot Difficulty Index = 100 / (1 + exp(RM / 0.075 s))**. RM = 0 gives 50, +0.15 s gives 12 and −0.15 s gives 88. The scale is absolute, not a rank: 50 always means "just reachable". It is reported only for **on-net shots**, since a miss needs no save. `difficulty_if_on_net` keeps the would-be value for misses.

## Results (39 on-net shots out of 73 detected)
- Median RM on net is 0.20 s (range 0.001 to 0.32). **64%** of on-net shots hit equipment he already had in place at release. The saving part was blocker 12, body 10, glove 7, right pad 6, left pad 4.
- **No on-net shot had a negative margin** with the typical curve, and none with the max-effort curve. Across all 73 shots, 19% have a negative margin (all of them misses). The hardest on-net shot, S0022 (glove side, 78 ft/s from 22 ft), has RM = +0.001 s and difficulty 50.
- Difficulty correlations (Spearman, on net): arrival time −0.71, distance −0.48, puck offset from his hips +0.42. Raw speed ≈ 0, because faster shots in this drill came from farther out (speed vs distance rho = +0.58). With distance and offset held fixed (OLS, R² = 0.58), faster shots do cut the margin (p = 0.005). Pass lateral distance has no effect (p = 0.36).
- **Reliability.** 500 bootstrap resamples of the shots refit the curves. Median 90% interval width for RM is 0.004 s (0.014 s for the 14 shots that needed movement). The difficulty ranking is almost unchanged: Spearman vs the point estimate has median 1.00 (0.996 among the movers only), and no shot moves more than 3 rank places. The sign of RM holds in ≥95% of resamples for 94.5% of shots.
- **Sensitivity.** Forcing a textbook 0.1 s reaction delay makes 10% of on-net shots negative. Ranks barely change (Spearman 0.97). The modelling choice matters more than sampling noise, and we report both.

## Limitations
One goalie and one drill, so the curves are *his* and come from this practice. Capability is estimated from **observed, not maximal** effort; we bracket it with the max-effort curve. The puck is modelled as a straight line, with no deflections, screens or dips. Equipment sizes are fixed estimates, and there is no stick. Reach is treated as equal in every direction within the plane, and the plane is fixed at his release depth, so moving out or back is ignored. There are no goal/save labels, so the index is checked against intuition, not against outcomes.

## Likely judge questions
1. **"Isn't it circular to estimate capability from the same shots you score?"** Partly, and we say so. The envelope is a 90th percentile pooled over all shots, so no single shot sets its own bar. The max-effort curve comes mostly from movement *outside* the release windows (the passing play). The bootstrap shows that dropping or repeating shots barely moves any score.
2. **"A reaction delay of zero is not physiologically realistic."** τ is measured from puck release, and goalies react to the wind-up, so this goalie is already moving at frame one. That is a finding. We also report a forced 0.1 s delay: rankings hold (rho 0.97) and 10% of on-net shots become unsaveable.
3. **"How would a coach use this?"** The isochrone map shows, for each shot, which areas of the net he could not cover in time from where he stood. Over many shots, the areas outside his 0.2 s isochrone show where his positioning leaves holes. Low-margin saves are the ones to review on video: S0022 (glove, 3.3 ft/s needed), S0012 (body, 2.2 ft/s) and S0043 (blocker, 2.4 ft/s), each with under 0.05 s to spare.
