# Can he get there in time?

For every pass, two clocks: how long the play gives him (the puck leaving the corner to the shot) and how long he needs to read the pass, push, slide across and stop on his ideal spot. If his clock is longer, the pass beat him and no coaching point about effort applies. If it is shorter, he had the time and the question is what he did with it.

Code: [in_time.py](../../src/creasegis/in_time.py). Results: [in_time.csv](in_time.csv) (summary), `data/derived/in_time.csv` (per shot).

![Spare time at the release for every rep, by how the rep ended](../figures/in_time.png)

## The two clocks

**Puck clock.** Clip time of the release minus the start of the pass. Median 1.33 s. The tighter deadline, the catch, is also kept (`catch_clock_s`).

**His clock.** Read time plus the time to move from where he stood at the pass to the ideal spot (the ghost's hips from [positioning.md](positioning.md)). The move is a straight push from a standstill: speed up at his push rate, hold at his top hip speed if the distance allows, slow down at his stopping rate. The clock stops when his hips drop under 3 ft/s, the same speed the set rule uses.

Every input is measured on his own reps in this practice, from the smoothed hip track between the pass and the release:

| | His best (90th percentile) | His usual (median) |
|---|---|---|
| Read: pass to hips moving ([time_budget.py](../../src/creasegis/time_budget.py)) | 0.16 s | 0.33 s |
| Push: hardest acceleration before top speed | 57 ft/s² | 31 ft/s² |
| Stop: hardest slowing after top speed | 46 ft/s² | 20 ft/s² |
| Top hip speed | 8.0 ft/s | 6.8 ft/s |

Push and top speed come from reps where the ideal spot was 3 ft or more away, so short shuffles don't pull them down. The stop comes from reps where he did get set. Reads of zero (he was already moving at the pass) are left out.

Each pass is then **out of reach** (puck clock shorter than his best clock), **only at his best** (long enough for his best, not his usual) or **in reach** (long enough at his usual pace).

## Results

| | Passes | Late reps |
|---|---|---|
| Out of reach | 0 (90% interval 0 to 0) | 0 |
| Only at his best | 3 (3 to 6) | 2 (2 to 4) |
| In reach at his usual pace | 70 (67 to 70) | 21 (19 to 21) |

Intervals come from 2,000 bootstrap resamples of his reps, remeasuring both clocks each time.

1. **No pass in this practice was out of reach.** At his best he could have been set before the shooter even had the puck on every rep. At his usual pace he could on 73% of them.
2. **The late reps split in two.** The 9 reps where he was still sliding at the release were tight: median spare time 0.06 s at his usual pace, and two (shots 45 and 60) needed better than his usual. The third pass that needed better than his usual, shot 52 (a 24.6 ft pass), is one he made. The 14 reps where he stopped off the angle line had plenty of time, median 0.69 s spare. Those are not timing problems. He got there and stopped in the wrong place, which matches the over-slide in the findings.
3. **Wide passes don't come faster; they need more travel.** The puck clock is about the same on passes 15 ft or more across (median 1.33 s) as on shorter ones (1.37 s). His spare time drops from 0.57 s to 0.33 s because the slide is longer.

## How far to trust it

- **His usual clock is a little quick.** On reps where he did get set, his real read plus move took a median 0.13 s longer than the usual clock, because real moves are not one clean straight push. Slowing the usual clock by that much leaves all 14 off-the-line reps in reach and 3 of the 9 still-sliding ones. The conclusion holds: the off-the-line reps had time, the sliding ones were close.
- **It doesn't predict who gets set any better than pass width.** Each rep's spare time, with his clock measured on the other reps, ranks made against missed reps with AUC 0.59; pass width alone gets 0.71. The spare time answers whether the time was there, not whether he will use it. Pass width also carries how far off line he tends to end up, which the clock doesn't.
- **One goalie, one practice, 73 reps.** Best and usual are his own percentiles, so they describe this goalie on this day. A different goalie or a game would give other numbers.
- **The ideal spot is his own usual depth on the puck line.** If a coach wants him deeper or higher, the distances and clocks change.
- **The start of the clip is the pass.** If he could read the pass before the puck moved, he had more time than the puck clock gives, so if anything these counts understate how often he had the time.
