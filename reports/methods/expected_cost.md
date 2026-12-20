# Expected cost per pass

How much net should a pass cost him, and how much did it? This joins the expected ready model to the net he gives away, so every pass gets an expected cost in square inches of net, set against what he actually gave away on that rep.

It is a shot difficulty measure from the goalie's side. Before the shooter picks a spot, the pass has already decided how far the goalie has to move and how likely he is to be set. A wide pass makes the same shot harder to stop because it often leaves net open that wouldn't be there on a short one.

Code: [expected_cost.py](../../src/creasegis/expected_cost.py). Results: [expected_cost.csv](expected_cost.csv) (estimates), [expected_cost_fit.csv](expected_cost_fit.csv) (held-out error), [expected_cost_calibration.csv](expected_cost_calibration.csv) (expected vs actual by pass width), `data/derived/expected_cost.csv` (per shot).

![Expected net given away against pass width](../figures/expected_cost.png)

## How it works

Cost is the positioning gap from [positioning.md](positioning.md): net open at release compared with his ideal-self ghost, in square inches. The net mouth is 3,456 in².

For a pass of a given width:

- **p** is his expected chance of being set before the release, from [expected_ready.md](expected_ready.md).
- **Expected gap** = p × (his average gap when set) + (1 − p) × (his average gap when not set).
- **Late cost** = (1 − p) × (the difference between those two averages). This is the part of the expected gap that comes from not being set in time.

"Not set" uses the Beat the Pass definition, so it includes reps where he was still sliding (9) and reps where he stopped but more than 1 degree off the angle line (14). The two give away about the same net (132 and 100 in² on average).

Every shot's expected values come from fits on the other 72 shots, so no shot helps predict itself. Intervals are 90% intervals from 2,000 bootstrap resamples of shots, refitting both parts each time.

## Results

| | Net given away (in²) | 90% interval |
|---|---|---|
| Average gap when set | 17 | −4 to 37 |
| Average gap when not set | 113 | 63 to 168 |
| Cost of not being set | 96 | 43 to 156 |
| Expected gap, 5 ft pass | 29 | 9 to 50 |
| Expected gap, 20 ft pass | 66 | 35 to 101 |
| Late cost, 5 ft pass | 13 | 4 to 25 |
| Late cost, 20 ft pass | 49 | 20 to 84 |
| Late cost, average pass this practice | 30 | 13 to 50 |

A 20 ft pass costs him about four times as much net through late setups as a 5 ft pass, around 49 in² against 13. Over the practice, about 30 of the 47 in² he gave away per shot is what the passes cost him through not being set.

Against what happened, split into thirds by pass width:

| Passes | Average width | Expected gap | Actual average gap |
|---|---|---|---|
| Shortest third | 6.9 ft | 32 | 36 |
| Middle third | 13.2 ft | 46 | 37 |
| Widest third | 19.2 ft | 63 | 69 |

The averages line up, with the middle third a little under what was expected.

## How much to trust it

The two links in the chain both hold up on their own. Pass width moves his chance of being set (expected_ready.md), and being set moves the gap by 96 in² (interval 43 to 156). Trimming the top and bottom 10% of gaps in each group barely changes that (93 in²), so it isn't driven by the two reps where he gave away more than 350 in².

What it can't do is predict the gap on a single rep. On held-out shots the expected cost does no better than his plain average gap (error 119.9 in² against 120.0). Even knowing after the fact whether he was set only brings that to 113.4 in², which explains about 11% of the variation. Most of the rep-to-rep spread in the gap comes from things other than timing, like which way he was off the line and how much net that angle happens to open.

So the expected cost is useful as a rating of how hard a pass is and as an average over many passes. The per-rep difference (actual minus expected) tells a coach which reps gave away much more than the pass warranted, but on any one rep that difference is mostly the gap itself.

## What was tested and dropped

A pass-width slope for the gap inside each group (set and not set) was tried. The slopes go in opposite directions (−2.4 in² per foot when set, +2.5 when not set), neither is clearly different from zero, and held-out error got worse (121.5 in²). Fitting the gap straight on pass width, without the set step, was also worse (121.7 in²).

## Limits and what comes next

One goalie and one practice, so this is his own baseline. Square inches of net aren't goals: a scoring-chance version would weight each open patch by how often shooters hit it. With more practices the same code refits on all of them, and with more goalies the two averages and the expected ready curve can each get one value per goalie, pulled toward the group.
