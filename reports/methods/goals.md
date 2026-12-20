# Open net in goals

The findings measure cost in square inches of net. This turns that into a scoring chance: out of 100 shots, how many would hit the net he left open?

Code: [goals.py](../../src/creasegis/goals.py). Results: [goals.csv](goals.csv) (summaries), [goals_check.csv](goals_check.csv) (checks), `data/derived/goals.csv` (per shot).

## Method

- **Where shots go.** The 73 points where the puck crossed the goal-line plane, misses included, are mirrored so the near and far post line up and smoothed with a Gaussian kernel (Scott's rule). This is how these shooters actually shot in this drill: 53% of their shots were on net.
- **Open net.** The same shadow model as the net-open numbers, at the moment of release. The open area here matches `exposed_actual_pct` to within 0.005 points.
- **Scoring chance.** For each rep, the share of 4,000 simulated shots that land in the open net. Each rep leaves its own shot out of the spread.
- **Cost of position.** The same chance with him moved to the ideal spot in the same stance (the ghost from [positioning.md](positioning.md)), subtracted from the chance where he was.

This is the chance the puck is on target into open net as it leaves the stick, before he reacts. He saves some of those, so it is a scoring chance, not a goal count.

## Results

Per 100 shots, using this drill's spread of shots (95% bootstrap intervals):

| | Where he was | From the ideal spot | Cost of his position |
|---|---|---|---|
| All shots | 16.8 | 16.4 | 0.4 (0.0 to 0.8) |
| Set at release | 17.3 | 17.1 | 0.2 (−0.3 to 0.6) |
| Still sliding at release | 15.7 | 14.2 | 1.5 (0.4 to 2.6) |

The costliest single rep is shot 3, still sliding on the glove side: 12.7 in 100, against 7.2 in 100 from the ideal spot.

## How sure we are

- **Calibration.** The estimate averages 16.8 in 100, and 19.2 in 100 of the actual shots went into open net. Close, slightly low.
- **Single shots.** It only weakly predicts whether a given shot found the hole (AUC 0.59). Most of what decides that is where the shooter happened to put the puck.
- **Kernel width.** Halving or doubling the smoothing moves the overall chance between 12.9 and 19.6 in 100. The cost of position stays between 0.3 and 0.6 overall and 1.2 to 1.6 when still sliding.
- **Shooters who pick their spot.** In a second model, shooters aim at the centre of the biggest hole, with a circular error of 2.0 ft. That error is sized so the share of shots on net matches this drill. The cost of his position then rises to 3.0 in 100 overall (1.8 to 4.2) and 4.5 in 100 when still sliding (2.3 to 7.4).

## Reading it

Being late is where his position costs real scoring chances: 1.5 to 4.5 more in every 100 shots, depending on whether shooters aim at the holes. When he is set, his position costs almost nothing. Across the whole session, the 47 sq in he gives away per shot is worth less than half a scoring chance per 100 shots with these shooters, because about half their shots miss the net anyway. Against shooters who pick their spot it is worth about 3 per 100. The coaching point is unchanged: getting set in time is what matters most.

## Limits

The shot spread comes from this one drill and these shooters. Game shooters are sharper and aim at holes, so the aim-at-the-hole model is probably closer to a game. The goalie's movement after the release isn't modelled. Puck and goalie come from separate tracking systems, so small alignment errors move the open area a little (see [coach_findings.md](../coach_findings.md), finding 3).
