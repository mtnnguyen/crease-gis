# Expected ready

How often should we expect him to be set before the shot, given the pass? The model answers that for every shot, which separates hard passes from mistakes on easy ones.

Code: [expected_ready.py](../../src/creasegis/expected_ready.py). Results: [expected_ready.csv](expected_ready.csv) (coefficients), [expected_ready_fit.csv](expected_ready_fit.csv) (accuracy), `data/derived/expected_ready.csv` (per shot).

![Expected ready against pass width](../figures/expected_ready.png)

## Model

- **Outcome:** set at release, meaning a Beat-the-Pass margin above zero. He was set on 50 of 73 shots.
- **Input:** how far across the pass travels, in feet (`pass_lateral_ft`).
- **Fit:** Bayesian logistic regression. The input is standardized, its coefficient has a Normal(0, 1) prior and the intercept a Normal(0, 2.5) prior. The posterior is summarized with a Laplace approximation (the mode and the inverse Hessian).
- **Expected value per shot:** each shot's expected chance comes from a fit on the other 72 shots (leave-one-out), so no shot helps predict itself.

## Results

Each extra foot of pass width multiplies his odds of being set by 0.88 (90% interval 0.81 to 0.95). Going from a short pass (5 ft across) to a wide one (20 ft), his expected chance of being set falls from about 87% to about 50%.

Held-out accuracy, leave-one-out:

| Model | AUC | Brier score |
|---|---|---|
| Pass width (used) | 0.67 | 0.204 |
| Pass width, time to shoot, side (tested) | 0.60 | 0.216 |
| Base rate, no skill | 0.50 | 0.222 |

Pass width beats the no-skill baseline, but not by much. It tells a coach which passes are hard. It doesn't predict any single rep well, because most of what decides a rep isn't in the model.

## What was tested and dropped

The first version also used the time from the pass to the release (pass time plus the shooter's hold) and whether the shot came from his blocker side. Neither coefficient could be told apart from zero (90% intervals −0.34 to 0.51 and −0.40 to 0.47 per standard deviation), and with them the model did worse on held-out shots. The app uses pass width alone. That choice was made after seeing these results, so the pass-width model should be checked again on new practices before anyone relies on it.

## In the app

Below the shot viewer, "Which passes are hard?" draws the same curve, its 90% interval and one dot per shot, next to the headline numbers and the held-out accuracy. Clicking a dot opens that shot. It reads `app/data/expected_ready.json`, which `expected_ready.py` writes alongside the figure.

Each shot's "Was he ready in time?" panel shows how often he is set on passes that wide. Two cases get a note:

- **Set in time, expected under 50%:** a hard pass he beat.
- **Not set, expected 75% or more:** a pass he usually beats, so worth a look on video.

## Limits and what comes next

[expected_cost.md](expected_cost.md) builds on this model to give each pass an expected cost in net given away.

One goalie and one practice, so this is his own baseline, not a league one. Pass width and shot distance are linked (wide passes tend to end in the inner slot), so the model can't say which of the two causes the delay. With more practices, the same code refits on all of them. With more goalies, the natural next step is a multilevel version with one curve per goalie, pulled toward the group average.
