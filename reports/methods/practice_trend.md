# Did he tire over the practice?

Does anything the entry measures get worse as the practice goes on, once pass width is held fixed? Short answer: no. Nothing got worse, and most measures got a little better.

Code: [practice_trend.py](../../src/creasegis/practice_trend.py). Results: [practice_trend.csv](practice_trend.csv) and [practice_trend_thirds.csv](practice_trend_thirds.csv).

## Why pass width and side have to be in the model

The practice was one block of glove-side shots (1 to 41) and then one block of blocker-side shots (42 to 81). Shot order and side are almost the same thing, so a plain trend over the session mostly compares the two sides. [fatigue.py](../../src/creasegis/fatigue.py) already showed that for the body measures (see [stats.md](stats.md)). Here every model has a side term, so the trend comes from change inside each block.

Pass width is the biggest thing that decides whether he gets set in time ([expected_ready.md](expected_ready.md)), so a run of wide passes late in a block would look like fatigue. It goes in every model too.

## What was tested

Five measures, each against shot order:

| Measure | What it is |
|---|---|
| Readiness | Set-at-Release score, 0 to 100 |
| Push | Fastest hip speed between the pass and the shot (ft/s) |
| Time from pass to set | Seconds from the pass until he is set. If he wasn't set at release this runs past the shot, capped at the puck's arrival |
| Set at release | Whether he was set in time |
| Net given away | Net open against his ideal spot (in²) |

Two models:

- **Pass width:** measure ~ shot order + side + pass width. This is the main one.
- **Same look:** adds shot distance and the time from the pass to the shot. The shooters changed the drill late in the glove block, so this checks whether the trend is just that.

Slopes are least squares with robust (HC3) errors, quoted as the change over 40 shots, about one block. p-values come from shuffling shot order inside each block 5,000 times, then Holm-adjusted across the five measures. The last column is the most fatigue the data still allow: the one-sided 95% limit in the direction fatigue would push each measure.

## Results, pass width held fixed

| Measure | Change over 40 shots | 95% interval | p (shuffle) | Holm p | Most fatigue allowed |
|---|---|---|---|---|---|
| Readiness | +10.9 points | −12.8 to +34.6 | 0.35 | 0.49 | 9 points lower |
| Push | −1.0 ft/s | −2.3 to +0.3 | 0.16 | 0.49 | 2.1 ft/s softer |
| Time from pass to set | −0.22 s | −0.54 to +0.10 | 0.18 | 0.49 | 0.05 s slower |
| Set at release | +34 points | +2 to +67 | 0.06 | 0.24 | none (at worst +7 points) |
| Net given away | −115 in² | −206 to −23 | 0.02 | 0.10 | none (at worst 38 in² less) |

With shot distance and time to shoot also held fixed, the estimates barely move: set at release +30 points (p = 0.11), net given away −100 in² (p = 0.03), time to set −0.31 s (p = 0.02). None clears the Holm bar (all 0.09 or more).

The only measure that moved the way tired legs would is the push, which got about 1 ft/s softer. But he got set sooner and more often over the same shots, which is the opposite of what fatigue does, so a softer push here reads as a calmer move, not a slower one.

## Where the change is

Splitting each block into thirds:

| Block | Shots | Set in time | Net given away | Push | Shot distance | Pass to shot |
|---|---|---|---|---|---|---|
| Glove side | 1-13 | 62% | 120 in² | 5.9 ft/s | 25.0 ft | 1.49 s |
| | 14-27 | 58% | 95 in² | 5.8 ft/s | 24.2 ft | 1.51 s |
| | 28-41 | 92% | −46 in² | 4.6 ft/s | 29.7 ft | 1.74 s |
| Blocker side | 42-55 | 58% | 44 in² | 5.9 ft/s | 23.5 ft | 1.42 s |
| | 57-68 | 64% | 4 in² | 6.7 ft/s | 24.1 ft | 1.39 s |
| | 69-81 | 75% | 63 in² | 5.7 ft/s | 24.0 ft | 1.44 s |

Almost all of the change is the last third of the glove block. There he was set on 12 of 13 shots, pushed softer, and gave away less net than his ideal spot. The shooters changed at the same time: more shots from 30 ft and out, with the puck held longer. Inside the glove block, holding distance and time fixed, he still got set sooner (−0.35 s per 40 shots, p = 0.02) and gave away less net (−182 in², p = 0.008). The blocker block shows no clear trend in any measure (all p ≥ 0.24).

## Reading it

- **No fatigue.** No measure got worse, and the data rule out more than a small drop: at most 9 readiness points or 0.05 s on his set over a block, and no room at all for his set rate to fall or for more net given away.
- **Possibly settling in.** He looked sharpest late in the first block. That is either a warm-up, learning this drill, or the shooters giving him easier looks; holding distance and time fixed leaves some of it, but with one stretch of one practice and five measures tested, it is a pattern to watch, not a finding.
- **Limits.** One goalie, one practice, about 40 shots a block. There is no clock time between shots, so this is shot order, not minutes. The two blocks can't be compared with each other for fatigue, because they are also the two sides.
