# Positioning Gap, Beat the Pass and Shot Threat: method note

Code: `src/creasegis/positioning.py` (ghost and gap), `beat_the_pass.py` (timing, Shot Threat), `coach_report.py` (pipeline, hot spots, tests), `coach_figures.py` (figures).
Run after viewshed, reachability and readiness: `PYTHONPATH=src python -m creasegis.coach_report` (about 20 s).
Outputs: `data/derived/shot_report.csv` (column guide in `shot_report_columns.md`), `data/derived/hotspots_v2.csv`, `reports/methods/finding_tests.csv`, `reports/methods/positioning_reliability.csv`, and `reports/figures/ghost_comparison.png`, `gap_decomposition.png`, `btp_vs_pass.png`, `weakness_map_v2.png`. The coach write-up is `reports/coach_findings.md`.

## Why v1 needed fixing

Two problems. First, Exposed Net % mostly tracks geometry: from a wide angle any goalie shows more net, so its Spearman correlation with shot angle is 0.59 and with distance 0.58, and the v1 exposure hot spots were simply the wide-angle shots. Second, the Difficulty index was squashed (on-net values 1 to 50, median 6), so most shots looked the same.

## 1. Positioning Gap: the "ideal self" ghost

For every shot we take his pose at release, cleaned exactly as in viewshed.py, so his actual exposure matches `viewshed_release.csv` to 1e-13. We then build a ghost by moving that same pose as one rigid piece around his MID_HIP:

1. Angle: slide sideways onto the line from the puck to the centre of the net.
2. Depth: slide along that line to his ideal depth.

The ghost keeps the way he faces. An earlier version also turned the whole skeleton to face the puck (square), but a rigid turn is not how a goalie squares up (shoulders and pads move separately), and it made the ghost expose more net than the real goalie on average (minus 15 in² per shot). An "ideal" that does worse than the goalie isn't a fair standard, so squareness is reported in degrees instead (`square_off_deg`, measured from the shoulder line averaged over the 3 frames up to release).

The ghost goes through the same viewshed as the real goalie: shadows cast from the puck onto the goal line, then measure the open net. **Positioning Gap = actual exposed % minus ghost exposed %.** The ghost has his exact body shape and stance, so the gap measures position only. The net is 6 x 4 ft = 3,456 in², so 1% of net = 34.56 in².

Depth. Depth is how far his hips are from the centre of the goal line, measured along the puck line. The main rule (`own_norm`) uses his own typical depth for that look: an OLS fit of depth on shot distance and angle across the session. He plays 0.044 ft shallower per degree of angle, and distance makes no difference for him. Goalies and coaches differ on depth style but agree on angle, so we hold angle to the textbook standard and depth to his own habit. Two other rules are in the sensitivity check: `crease_top` (the deepest spot with both skates inside the 6 ft crease) and `none` (keep his actual depth). With no cap, the depth that minimises exposure is always "as far out as possible", because shadows grow as he moves toward the shooter. That is why the aggressive rule stops at the crease.

Splitting the gap. Applying the fixes one at a time does not give parts that add up, because shadows overlap. So we compute exposure for all 4 combinations of the two fixes and take Shapley values, which average each fix's contribution over both orders it could be applied in. The parts add up to the total exactly (largest error 2e-15). The gap is also split by net quadrant (near/far side x high/low at 2 ft, where near is the shooter's side), and those four add up to the gap in in².

Checks. The angle offset agrees with readiness.py's centering (r = 0.99), and squareness agrees with readiness squareness (r = 0.94). The gap barely depends on geometry: Spearman minus 0.10 with shot angle and minus 0.20 with distance, against 0.59 and 0.58 for raw exposure. The silhouettes and ghost outlines were checked by eye in `ghost_comparison.png`.

## 2. Beat the Pass timing

| Moment or measure | Definition |
|---|---|
| Pass start | First frame the puck moves faster than 10 ft/s. The clips start at the pass: frame 0 or 1 in 61 of 73 reps, within 0.1 s in 68 |
| Reception, release | From events.py |
| Set moment | Start of the last unbroken run of frames, ending at release, with hip speed under 3 ft/s and hips within 1 degree of the puck-to-net-centre line (angle measured at the puck, puck interpolated through tracking gaps) |
| Beat-the-Pass margin | Release time minus set moment. If he is not set at release it is negative: minus the time after release until he first meets the set rule (angle judged from the release point), capped at the puck's arrival |
| Set before reception | The set moment came before the shooter had the puck |
| One-timer | Release within 0.1 s of reception (48% of reps) |
| Pass width, wide pass | How far across (in y) the puck travels from its start to the release point; wide = 15 ft or more (28 of 73 reps) |
| Pass angle change | Change in the puck's bearing from net centre, start vs release |
| Move efficiency | Straight-line hip distance from pass start to release, divided by the hip path length |
| Pushes | Hip-speed peaks above 3 ft/s with prominence 1 ft/s, at least 0.1 s apart |

Why these thresholds. The 3 ft/s rule comes from readiness.py. On the post his hips read about 0.5 ft/s, and his pushes peak around 6 ft/s. The 1 degree tolerance comes from the cost of being off the line: the median angle part of the gap is about 0 in² within 0.5 degrees, 13 in² at 0.5 to 1, 92 in² at 1 to 2, and 271 in² past 2 degrees. One degree is where being off starts to cost real net. At a typical distance in this drill it is about 4 in of hip position. Every pass starts in the corner at roughly 26 ft from the middle, so pass width mostly tells you how central the shooter is. It predicts the margin better than the angle change does (Spearman minus 0.47 vs minus 0.19), because shots from far out swing the angle a lot but give him a long time.

## 3. Shot Threat (replaces Difficulty)

Shot Threat = session percentile of the mean of three session percentiles:

- time pressure (less puck travel time to his hips, from reachability.py),
- required movement (distance from his hips to where the shot is going, seen along the shot line, with the crossing point clipped to the net so misses count as aimed at the nearest part of the net), and
- the angle change forced by the pass.

It runs 0 to 100, with 50 = a typical look in this session. It is transparent and has no fitted weights. It agrees with the physics check: Spearman minus 0.50 with Reaction Margin on all shots and minus 0.58 on on-net shots. Reaction Margin stays as the "was it saveable" check, and no on-net shot had a negative margin. Required movement matches reachability's puck offset on on-net shots (r = 1.00), because with a parallel projection along the shot the offset is the same in any plane.

## 4. Hot spots v2

Same Getis-Ord Gi* setup as hotspots.py: k = 6 nearest release points, row-standardised, 999 permutations, seed 207. The three variables are net given away (gap in in²), lateness (late_s = minus the margin, with margins over 0.5 s counted as 0.5 so long holds don't create fake cold spots) and Shot Threat.

Bug fix in hotspots.py. esda's `G_Local` divides by the sum of the values. For a variable that sums to a negative number, the z-scores flip sign and hot and cold swap. v1's time pressure (minus Reaction Margin) was hit by this, so its labels were inverted. Every variable is now shifted to start at 0 before Gi*. That leaves the z-scores unchanged (shifting by 2 or by 100 gives identical z), and p-values were never affected. As a check, the shifted z-scores match the textbook Getis-Ord formula computed by hand (correlation 1.00), while the unshifted ones correlate minus 1.00. v1's `hotspots.csv`, `hotspot_summary.csv` and `weakness_map.png` were re-run.

Results. Lateness: 18 hot reps, 17 of them in the inner slot on both sides (13 to 26 ft out), and 12 cold, all on the glove side from 22 ft and out. Shot Threat: 27 hot, 22 of them in the inner slot. Net given away: only 2 hot reps and 13 cold (mostly from the outer slot), so it doesn't cluster by location once geometry is taken out. That is useful in itself: unlike raw exposure in v1, where the hot spots were just the wide angles, the gap is about him and not about where the shooter stands. The inner-slot "not set" finding from v1 holds up under the stricter definition.

## 5. Reliability (`positioning_reliability.csv`)

- Session means, 500 bootstrap resamples (finding_tests.csv draws its own 500, so its intervals can differ in the second decimal). Gap 1.36% (95% CI 0.58 to 2.10), i.e. 47 in² per shot. Angle part 1.28% (0.58 to 2.14), depth 0.08% (minus 0.33 to 0.51). Margin 0.26 s (0.17 to 0.34). Set at release 68% (56 to 78%).
- Gap sensitivity, Spearman of per-shot ranks vs the main version. Crease-top depth: 0.90 for the gap and 0.98 for the angle part. No depth fix: 0.71 and 0.99. All radii x0.8: 0.99 and 0.98. All radii x1.2: 0.99 and 0.96. The angle part is the most stable piece.
- Timing sensitivity. Set speed 2.5 and 3.5 ft/s: margin ranks 0.97 and 0.98. Angle tolerance 0.75 and 1.5 degrees: 0.79 and 0.84. The set rate moves between 58 and 78%, but the long-pass effect stays between minus 29 and minus 44 points, and the reaction-time cost of being late between 0.05 and 0.08 s.
- Odd vs even shots. Margin 0.25 vs 0.27 s (p = 0.83), set at release 68% vs 69% (p = 0.99). Long-pass effect minus 28 and minus 47 points. Glove-side angle effect plus 1.5 and plus 3.5 percentage points (but see the tracking-alignment caveat below). Pairing each odd shot with the next even shot, the margin correlates at Spearman 0.36 (p = 0.03), so some of being late carries from one rep to the next. Readiness did not show this.

## Limitations

- One goalie, one practice, one drill. Everything is relative to him.
- Shooter side and time in practice are the same thing here (right-side shooters were shots 1 to 41), so side effects could be first-half effects.
- The glove hand is inferred: his left wrist is held higher on 90% of reps, which fits a regular catch.
- The body is 19 keypoints plus assumed equipment sizes, and there is no stick. In² values depend on those sizes, but rankings hold.
- Squareness is measured from the shoulder line only. If his pads are square and only the shoulders turn, the degrees will overstate how far off square he is.
- Puck and goalie come from two separate tracking systems. A side-to-side difference that depends on an inch or two of alignment between them (like glove-side over-sliding, see coach_findings.md) can't be separated from a calibration offset.
- MID_HIP stands in for the centre of his body when judging angle.
- The thresholds (3 ft/s, 1 degree, 15 ft, 0.1 s) are judgment calls, backed by the checks above.
- There are no goals or saves in the data, so cost is measured in open net and Reaction Margin.

## Likely judge questions

1. **"Isn't the ideal position just your opinion?"** For angle there is one answer every goalie coach agrees on: on the line from the puck to the middle of the net. For depth we use his own norm, so we never impose a style, and the stricter top-of-crease rule ranks shots almost the same (Spearman 0.90). The ghost keeps his exact body shape, so the gap can't be blamed on size or stance.
2. **"Exposure is mostly geometry. How do you know this measures the goalie?"** The ghost and the real goalie are seen from the same puck with the same body, so geometry cancels in the difference. Measured: the gap correlates minus 0.10 with shot angle, against 0.59 for raw exposure, and it no longer clusters by location at all, unlike raw exposure's wide-angle band.
3. **"Your definition of 'set' drives the results. What if you change it?"** We ran four alternative thresholds. The long-pass effect stays between 29 and 44 points and the reaction-time cost between 0.05 and 0.08 s, and both show up in odd and even shots separately. The reaction-time cost uses the reachability model, which has nothing to do with the set rule.
4. **"73 shots of one goalie: why should a coach trust this?"** We don't claim it generalises to other goalies. The findings are comparisons within this goalie, each with a CI and a permutation test, and we flag the side and time confound. The pipeline runs on any goalie's session, so a coach would use it rep by rep and week by week. The next step is a second session with alternating sides and save outcomes.
