# Data sources: what is measured, worked out, or drawn

## The data

Everything comes from the SPL Open Data goalie set, `hockey/goalie/data` in [Sport-Performance-Lab/SPL-Open-Data](https://github.com/Sport-Performance-Lab/SPL-Open-Data/tree/main/hockey/goalie). `python -m creasegis.fetch_data` copies that folder into `data/raw/` unchanged.

Checked against the source on 21 Dec 2026 (SPL commit `d510cc4`, 9 Nov 2026):

- The 81 files in `data/raw/` are byte for byte the same as SPL's.
- They match SPL's README: one session (6 Aug 2026), one goalie (P0001), shots S0001 to S0081, goalie and puck both at 60 Hz, 19 keypoints with no missing values, positions in feet, `time` in milliseconds (the loader divides by 1,000).
- 25,450 frames, 3 to 9.5 s per clip. The puck is missing on a median 30% of frames, as SPL describes (no puck values are filled in by SPL).
- A fresh run of the pipeline on these files gives the committed results again. The only differences are in the 12th decimal place, plus PNG and GEOS noise.

73 of the 81 clips have a clean release and are used. The other 8 (S0016, S0019, S0038, S0044, S0050, S0056, S0061, S0079) are left out by `events.py`.

No outside data goes into any analysis. Iaboni et al. (LINHAC 2025) is cited for the net visibility idea. A handful of published numbers (NHL pass tracking and goalie studies) are put next to his in [benchmarks.md](benchmarks.md) for comparison only; they are listed with their sources in [published_numbers.csv](published_numbers.csv) and don't feed any model.

## Measured

Straight from the tracking, after cleaning:

- The goalie's 19 joints and the puck position and speed on every frame.
- Catch, release, shot speed and the shot line (fitted to the puck over the first 0.2 s after release).
- Pass width, time from pass to shot, his hip speed, depth, distance off the angle line, head direction and knee height.

SPL already smooths the joints (Savitzky-Golay, 11 frames). `tracks.py` smooths the hip track again with a 9-frame window so that speeds can be read off it. The 3 ft/s "set" rule is applied to that track.

## Worked out from the measurements, with choices of ours

These are calculations on the tracking. The choices behind them are stated and tested in the methods notes.

- **Set**: hips under 3 ft/s and within 1 degree of the angle line until the release. The thresholds are our call; the long-pass finding holds from 2.5 to 3.5 ft/s and 0.75 to 1.5 degrees.
- **Net open and net given away**: his tracked joints with padding of an assumed size (`CFG` in `viewshed.py`: pads about 11 in wide, the NHL limit, and a ball 1.2 ft across at each wrist for the blocker and glove, because which way his hands face isn't tracked). The square inches depend on those sizes, about a quarter up or down when every piece is 20% bigger or smaller, but the ranking of reps does not (Spearman 0.99).
- **Usual depth and the ideal spot**: his own median depth for that look, so it is a standard set by him, not a coaching rule.
- **Glove side**: not in the data. We take his left hand as the glove because his left wrist is higher at the release on 90% of reps. Every glove side and blocker side label rests on this.
- **One-timer**: puck released within 0.1 s of the catch.
- **Shot Threat and Readiness**: indexes of our own, each an equal-weight mix of measures, scored against his other reps (50 is a typical rep for him).
- **Similar passes and his best rep on one**: the five reps on the same side closest in shot spot, pass width and time from pass to shot, each scaled by its spread. Five is our call; three and seven give the same result ([own_best.md](own_best.md)).
- **Expected ready, expected cost, can he get there in time, scoring chance, hot spots**: models fitted on this one practice. Each note says how well they hold up on held-out shots.

## Drawn for the replay

These make the replay look right and feed no number on the site or in the findings:

- **The shooter.** Only the goalie and the puck were tracked. The catch point, carry speed and release are taken from the puck. The skate-in, strides, body and stick are drawn. Every shooter is drawn as a left-handed shot; handedness isn't in the data.
- **The goalie's gear.** Mask, pads, blocker, glove and skates are hung off his tracked joints. Ankles and knees are held at least a few inches off the ice so skates and pads don't sink into it; in the raw data the ankle joints sit a median 2.6 in off the ice and are below it on about a fifth of samples.
- **The goalie's stick.** Not tracked. On low saves the blade is placed at the contact point.
- **The puck path at a save.** The replay uses every other frame (30 Hz). On a save the path is drawn through the contact point found in the full 60 Hz puck data (`contact.py`), so the turn happens where the tracking shows it.
- **His best rep on a similar pass (amber goalie).** That rep's own tracked joints, placed in this rep's replay and started at the same moment of the pass. It is a different play: the shot spot, pass and time to shoot differ a little (median 3.5 ft, 2 ft and 0.18 s).
- **The net and rink.** NHL sizes (6 by 4 ft net, goal line at x = 89 ft, as in SPL's coordinates).
