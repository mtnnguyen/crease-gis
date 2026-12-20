# Time-split check

Do the findings hold when you only look at shots later in the practice? This check splits the session in time and tests each finding separately in each half.

Code: [time_split.py](../../src/creasegis/time_split.py). Results: [time_split.csv](time_split.csv).

## How the split works

The practice ran as one block of glove-side shots (shots 1 to 41) and then one block of blocker-side shots (42 to 81). A plain first-half/second-half split would compare the two sides, not early and late. So each side's block is split in time: the early half is the first 19 glove-side and first 17 blocker-side shots, and the late half is the other 37. Both halves hold both sides.

The tests, their expected directions and the rule for "holds" were fixed before the check was run. Each uses the same measure as [coach_findings.md](../coach_findings.md). A finding holds if the late half shows the expected direction with a one-sided p below 0.05. Permutation tests shuffle labels within each side, so the side mix never changes.

## Results

| Finding | Early half (36 shots) | Late half (37 shots) | Holds in the late half? |
|---|---|---|---|
| 1. Long passes beat him: set at release, 15+ ft passes vs shorter | 50% vs 73% (p = 0.15) | 43% vs 91% (p = 0.004) | Yes |
| 2. He over-slides: hip offset toward the far post, sides weighted equally | 2.0 in past the line (p < 0.001) | 1.6 in past (p = 0.002) | Yes |
| 2. Reps more than 1° off that went past to the far post | 8 of 10 (p = 0.055) | 6 of 7 (p = 0.06) | Same direction, too few reps to test |
| 3. Deeper on the blocker side, distance and angle held fixed | 6.7 in (p < 0.001) | 13.6 in (p < 0.001) | Yes |
| 4. Being late costs net: net given away, still sliding vs set | 122 sq in more (p = 0.02) | 100 sq in more (p = 0.08) | Same direction, only 4 still-sliding reps |
| Expected ready model, fitted on the early half only | | AUC 0.83 on the late half (p = 0.002); Brier 0.181 vs 0.205 for the base rate | Yes |

## Reading it

All five findings point the same way in both halves. Four reach significance in the late half on their own. The two that don't (the far-post count and the cost of being late) rest on 7 and 4 reps in that half, so they can't fail or pass a test of this size. Their estimates are close to the full-session values.

The long-pass effect is weaker in the early half (23 points, not significant on its own) and stronger in the late half (48 points). The full-session number (36 points) sits between them. This is a split of one practice, so it says the patterns are stable within the session. It is not a test on a different day or a different goalie.

The expected ready model did better on the late half (AUC 0.83) than in leave-one-out across the whole session (0.67). With 37 shots, that gap is within noise. The useful result is that a model fitted only on early shots still ranks the late ones well above chance.
