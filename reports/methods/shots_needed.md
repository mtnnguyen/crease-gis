# How many shots does it take?

Every number in this entry comes from one practice of 73 clean shots. This note asks how far each one could still move, how that range narrows as shots are added, and how many shots a team would need to rate any goalie the same way.

Code: [shots_needed.py](../../src/creasegis/shots_needed.py). Results: [shots_needed.csv](shots_needed.csv) (shots needed for each target), [shots_needed_curves.csv](shots_needed_curves.csv) (range at every shot count), [shots_needed_order.csv](shots_needed_order.csv) (estimates after each shot, in practice order), [shots_needed_learning.csv](shots_needed_learning.csv) (held-out accuracy against training shots).

![How sure each number is against the number of shots](../figures/shots_needed.png)

## Short answer

| To know | Shots | Practices like this one |
|---|---|---|
| Any goalie's set rate within 10 points either way | 68 | 1 |
| Net given away per shot within 30 in² (a quarter blocker face) | 45 | under 1 |
| Whether being late costs net at all (9 times in 10) | 80 | about 1 |
| The wide-pass effect, for a goalie as affected as P0001 (9 times in 10) | 90 | 1¼ |
| Two goalies 15 points apart in set rate (65% vs 80%), per goalie | 136 | 2 |
| Any goalie's set rate within 5 points either way | 271 | 3½ to 4 |
| What being late costs, within 30 in² | 250 | 3½ |
| The wide-pass effect, for a goalie half as affected (9 times in 10) | 340 | 4½ to 5 |

So one practice is enough to say whether a goalie is usually set in time and roughly how much net he gives away. It is not enough to compare two goalies on set rate, or to put a number on what being late costs, or to find a weaker wide-pass effect. Four or five practices of the same drill would cover everything this entry reports.

## Method

**Ranges.** For each shot count n from 10 to 400, n shots are drawn with replacement from his 73, 2,000 times, and the middle 90% of the estimates is the range. Up to 73 that is how sure we'd be with fewer shots of this practice. Past 73 it is a projection: it assumes his next shots look like these (same drill, same mix of passes). Three measures:

- **Set in time:** share of shots with a Beat the Pass margin above zero. 68% from 73 shots, range 59% to 77%.
- **Net given away per shot:** against his ideal spot. 47 in², range 25 to 69.
- **Extra net when not set:** mean on reps where he wasn't set minus mean where he was, the number that drives [expected_cost.md](expected_cost.md). 96 in², range 42 to 154. Only about one rep in three is late, so this one narrows slowest.

"Any goalie" for set rate uses a goalie set 50% of the time, where a share is hardest to pin down (90% interval half-width 1.645 × √(p(1 − p)/n)). His own rate, 68%, needs a few shots fewer.

**Telling two goalies apart.** Shots per goalie for a two-sided test at 5% to pick up the difference 80% of the time: 65% vs 80% set rate (normal approximation for two shares), and half a blocker face (60 in²) of net given away per shot, using his rep-to-rep spread (SD 119 in²) for both goalies.

**The model.** For the expected ready model the question is whether a fit on n shots finds the wide-pass effect at all: its 90% interval for the odds per foot sits wholly below 1. Shots are simulated rather than resampled: pass widths are drawn from this practice and the outcome from the fitted curve, for a goalie who loses wide passes as much as P0001 (odds × 0.88 per foot) and one half as affected (× 0.94 per foot, same average set rate). Each shot count gets 300 fits, and the share found is smoothed so it can't go down as shots are added. Resampling his own shots would quietly assume the effect is exactly the one this practice showed.

**Learning curve.** The model is fitted on n of the 73 shots and scored on the rest (Brier skill against the training shots' set rate), 300 random splits for each n from 15 to 63.

**Practice order.** The set rate and the model are refitted after each shot in the order they were taken. The first 41 shots in the practice were glove side and the rest blocker side, so this view mixes more shots with a change of side.

## Results

**The wide-pass effect.** With 73 shots, a goalie as affected as P0001 gives the model about an 80% chance of finding the effect, so finding it here was likely but not certain. It reaches 9 in 10 at about 90 shots. For a goalie half as affected, 73 shots find it only about a third of the time, and it takes about 340.

In practice order the model had found the effect by the 20th shot. From the 25th shot on, the estimate stayed between 0.82 and 0.89 per foot, and the full-practice value is 0.88. The glove-side block alone (the first 41 clean shots) gave 0.83, so the change of side didn't move it much.

**Still learning.** Fitted on 15 shots and tested on the other 58, the model already beats his plain set rate on about 87% of splits. Its edge on held-out shots grows slowly with more training shots (median Brier skill 0.07 at 15 shots, about 0.11 from 47 on, noisier past that because the test set gets small). It hadn't levelled off when the shots ran out, which fits the [time-split check](time_split.md): fitted on the early shots only, it ranked the late ones well.

## Limits

- Shots are treated as independent reps. Shots in a run from the same shooter, or a goalie warming into the drill, would make the real ranges a little wider than shown.
- Everything past 73 shots is a projection from one goalie in one practice. Another goalie's spread could differ, though the set-rate figure for any goalie already uses the hardest case.
- The shot counts are for this drill. In games, passes come from more places and a rep is harder to define, so a game count would be higher.
- "Rating a goalie" here means pinning down his own numbers. Placing him against a league needs other goalies in the same drill; with them the natural next step is a multilevel model that pulls each goalie's curve toward the group, which needs fewer shots per goalie.

## In the app

"How many shots does it take to rate a goalie?" in the findings draws the three ranges and the chance the model finds the effect, out to 400 shots, with a slider. It reads `app/data/shots_needed.json`, written by this step.
