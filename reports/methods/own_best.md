# His best rep on a similar pass

Every rep set against his own reps on nearly the same look, from the same practice. No other goalie and no outside numbers come into it.

Code: [own_best.py](../../src/creasegis/own_best.py). Results: [own_best_tests.csv](own_best_tests.csv), per rep in `data/derived/own_best.csv`, and `app/data/own_best.json` for the site.

## Short answer

- On every one of his 23 late reps, at least one of the five most similar passes in the practice was one he beat. So the bar for each of those reps is one he has already cleared in the same drill.
- Late reps gave away a median 40 in² more net than his usual on the same look (the middle of the five similar reps). Set reps gave away 10 in² less than theirs.
- Against his usual on the same pass, the reps that cost him net are the ones where he stopped further past the puck line. Starting his push later, pushing softer, getting his head round later and starting further from his spot show no clear link. This matches the over-slide finding and the "where, not when" result in [in_time.md](in_time.md), this time with the pass held fixed.

## Finding similar passes

Only what the puck did goes into the match, since that is the shooters' side of the play and nothing he controls:

| Feature | What it is |
|---|---|
| `release_x`, `release_y` | Where the shot was taken from (ft) |
| `pass_lateral_ft` | How far across the pass travelled (ft) |
| `puck_clock_s` | Time from the pass to the shot (s) |

Matches come from the same side of the net only, so the push goes the same way. On this practice that also keeps glove-side reps with glove-side reps (shots 1 to 41) and blocker-side reps with blocker-side reps (42 to 81). Each feature is scaled by its spread on that side and the five nearest reps by straight-line distance are the similar passes.

How close the matches are (median, and 90th percentile, rep against its best):

| | Median | 90th percentile |
|---|---|---|
| Distance between shot spots | 3.5 ft | 6.1 ft |
| Difference in pass width | 2.0 ft | 5.1 ft |
| Difference in time from pass to shot | 0.18 s | 0.43 s |

With 35 to 38 reps per side, these are near matches, not identical plays.

Do similar passes play alike? His set rate on the five similar reps ranks his reps by whether he was set with AUC 0.67, against a median 0.47 for five random reps from the same side (p = 0.002 from 2,000 random draws). That's about as good as pass width alone in the expected ready model (held-out AUC 0.67, [expected_ready.md](expected_ready.md)). So the match is a fair "same look", but it knows no more about a rep than the pass width does.

## His best and his usual

- **His best on a similar pass**: of the five, the one where he was set in time and gave away the least net. If none of the five was set it would be the one that gave away the least net and the site says so; in this practice every rep has at least one set rep among its five.
- **His usual on the same look**: the median of the five on each measure.

Picking the best of five always flatters the comparison: some of the gap to the best is just the luck of a good rep. That's why the tests below use his usual, and the site shows both columns.

Net given away can be below zero: he covered more net than he would have from his ideal spot for that shot, usually by standing a little further out than his usual depth.

29 different reps end up as someone's best. Shot 9 and shot 57 are the best for six reps each.

## What differs on the reps that cost him

For every rep, each measure minus his usual on the same look, then the Spearman correlation of that difference with the difference in net given away. p-values from 10,000 shuffles, Holm-adjusted across the seven measures.

| Measure (this rep minus his usual) | Spearman | Adjusted p |
|---|---|---|
| Where he stopped against the puck line (+ = short side) | -0.62 | 0.001 |
| Hip speed at the shot | 0.23 | 0.33 |
| Start of his push (s after the pass) | 0.17 | 0.80 |
| Head on the shooter (s after the pass) | 0.14 | 0.90 |
| Hardest push | 0.12 | 0.97 |
| Distance to his spot | -0.06 | 1.00 |
| Depth against his usual | -0.01 | 1.00 |

The stop is the only clear one: further past the line toward the far post than usual, more net given away. Part of that is built in, because net given away is worked out from where he stands and the "set" rule asks for him to be within 1 degree of the puck line. The useful result is the other half: with the pass held fixed, his bad reps don't start later or push softer than his good ones.

By how the rep ended, median difference from his usual (sign-flip test, 10,000 flips):

| Reps | n | Push start | Hip speed at the shot | Against the puck line |
|---|---|---|---|---|
| Still sliding at the shot | 9 | +0.08 s (p 0.45) | +0.8 ft/s (p 0.06) | -0.07 ft (p 0.45) |
| Stopped off the line | 14 | +0.03 s (p 0.55) | 0.0 ft/s (p 1.0) | -0.22 ft (p 0.11) |
| Set in time | 50 | 0.00 s (p 1.0) | -0.05 ft/s (p 0.57) | +0.02 ft (p 0.38) |

The still-sliding reps lean toward a slightly later push and more speed at the shot, but with 9 reps neither is clear.

## Checks

- **Number of similar passes.** With three or seven instead of five, the stop stays the only clear link (Spearman -0.66 and -0.54, adjusted p 0.001 both); push start (0.21, 0.15) and hardest push (0.16, 0.10) stay unclear. 22 of 23 late reps have a set rep among their three most similar, 23 of 23 among seven. Against the single most similar rep alone it's 14 of 23.
- **Side and order.** Matching within a side also matches within a block of the practice, so the comparison doesn't mix the glove-side and blocker-side blocks. It doesn't hold shot order fixed inside a block; [practice_trend.md](practice_trend.md) found no fatigue to worry about there.

## In the replay

"Show it in the replay" draws his best rep on a similar pass as a see-through amber goalie next to the tracked one, started at the same moment of the pass, so both clips run on the same clock from the pass. A dashed mark on the timeline shows when he was set on that rep. The two plays are near matches, not the same play: the shot spot and the pass differ by the amounts above, so the amber goalie's ideal spot is a little different too.

## Limits

- One goalie, one practice, 73 reps. Five similar passes come from 35 to 38 reps on a side.
- The match uses the puck only. Where he started each rep isn't matched; it is compared in the table instead (distance to his spot), and it doesn't differ on the reps that cost him.
- Glove side is inferred (his left wrist is higher at the release on 90% of reps), as everywhere else in the entry.
