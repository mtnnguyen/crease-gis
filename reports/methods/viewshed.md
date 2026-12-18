# Exposed Net %: viewshed method note

Code: `src/creasegis/viewshed.py` (figures: `viewshed_plots.py`). Outputs: `data/derived/viewshed_release.csv`, `data/derived/viewshed_timeseries.csv`, `reports/figures/viewshed_*.png`.

## What a viewshed is
In GIS, a viewshed is the set of places an observer can see from one spot, given that terrain blocks some lines of sight. The usual input is an elevation model and an observer location, and the output is a visible / not visible map.

## How we adapted it
- **Observer:** the puck at the release point (from `events.py`).
- **Terrain:** the goalie's body. We turn the 19 keypoints into a simple 3D "occupancy model": capsules (a line segment with a radius) for torso, shoulders, upper arms, forearms, thighs and leg pads, plus spheres for the head, blocker and glove.
- **Target:** the net mouth, a 6 x 4 ft rectangle on the goal line (x = 89).

We cast the body's "shadow" onto the goal-line plane from the puck: each capsule end is projected along the line from the puck to the net, and its radius grows by the distance ratio (things closer to the shooter cast bigger shadows). We union the shadows with shapely, intersect them with the net rectangle, and the uncovered part is what the shooter can see.

**Exposed Net % = uncovered net area / 24 ft².** We also split it into zones from the shooter's view (high/low at z = 2 ft, left/right at the centre, plus near/far relative to the shooter) and a **five-hole** zone: the strip between the two projected leg pads below 1.2 ft. `target_exposed` says whether the point where the shot line crosses the goal line was in the open area. The time series repeats this every frame from release to arrival. The eye stays at the release point, so the only thing that changes is the goalie.

Before modelling we clean the keypoints: a 5-frame median filter, then any limb whose length is more than 35% off that shot's median is rebuilt from the nearest good frame. This changes Exposed Net % by at most 1.4 points on any shot.

## Assumptions (all in one `CFG` dict, in feet)
Chest protector width 1.5 (torso radius 0.75); leg pad half-width 0.45, extended from ankle to ice; thigh 0.40; arms 0.30; head 0.45; blocker and glove 0.60 spheres. The stick is off by default; turning it on lowers the mean by about 3 points.

## Key results (73 shots, release frame)
- Mean exposure **34.7%**, median **36.0%** (range 21 to 46%). Shooter on left 33.8%, on right 35.5%.
- Close, central shots (< 25 ft, < 25°) are covered best: 28.5% vs 36.3% for the rest. Exposure rises with angle and with distance (Spearman about 0.6 for each).
- The **far side high** is the hardest target (25% open) and the **five-hole** the most open (44%). Near-side low is 41%.
- From release to arrival, total exposure barely changes (+0.7 points), but it moves around: the five-hole closes by 26 points while the high zones open by 5 to 8. That is the butterfly trade-off, made measurable. 36% of on-net shot lines aimed at open net at release; by arrival only 21% did.

## Limitations
- Keypoints only: we don't know where the glove faces, how the blocker is angled, or where the stick is. Hands are spheres, so they are a face-on upper bound.
- **The absolute level depends on the radii.** Scaling every radius by ±20% moves the mean from 47% to 25%. The ranking of shots barely changes (Spearman 0.97 to 0.99), so treat it as a *relative* measure (shot vs shot, early vs late), not a calibrated probability.
- The release point gives one eye. Real pucks have size (we treat the puck as a point), and shots can curve or deflect.
- One goalie, one drill, 73 detected shots. Only 39 of the shot lines were on net.

## Likely judge questions
1. **"Why not just measure how far the goalie is from the centre line?"** Angle and depth summarise *where* he is. A viewshed also captures his *shape*: a butterfly at the top of the crease and a stand-up at the same spot leave different holes. Our zone breakdown shows which holes.
2. **"Your radii are guesses. Doesn't that make the numbers meaningless?"** The absolute % moves with the radii, and we say so. Comparisons are stable: shot rankings correlate 0.97 or more under ±20% radii. The findings we report are comparisons (close vs wide, five-hole vs high, release vs arrival). With equipment measurements or a proper pad-and-glove model, the same pipeline gives calibrated numbers.
3. **"Does exposure relate to goals?"** We don't have save/goal outcomes in this data, so we check against `target_exposed`. Shots aimed at open net come from slightly more exposed looks (36.7% vs 33.3%). The next step is outcome data, i.e. whether shots into exposed areas score more.
