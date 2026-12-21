# Stats methods note: tracking quality, Readiness, fatigue

*One goalie, one session, 81 shots (73 with a detected release). Everything below is relative to this goalie.*
Reproduce with: `PYTHONPATH=src python -m creasegis.quality && python -m creasegis.readiness && python -m creasegis.fatigue`

## 1. Can we trust the tracking? (`quality.py`)
Bones don't change length, so if the tracked shin suddenly measures 5 ft, the knee or the ankle is wrong in that frame. For 10 body segments we flag a frame when the segment is more than **3 robust SDs** (1.4826 × MAD) from its session median. We then blame the joint whose segments are *all* broken (a bad knee breaks the thigh and the shin, a bad ankle breaks only the shin). Any joint moving faster than 40 ft/s between frames is also flagged. MID_HIP counts as bad when either hip is bad.

- **Glitch rates:** left ankle 7.7%, shoulders 6.3 to 6.8%, right ankle 4.4%, wrists 3.6 to 3.7%, MID_HIP 3.0%, knees under 1%. Overall about 2.3% of joint-frames. The right shin's raw SD of 4 ft falls to a robust SD of 0.28 ft once the glitches are removed. The head joints show 0% because only the speed check can flag them (they belong to no segment). (`figures/glitch_rate_by_joint.png`)
- **Drift:** per-shot median segment lengths do **not** change over the session. The skeleton scale changes by −0.2% per 10 shots, 95% CI [−0.7%, +0.2%], p = 0.33. No single segment shows a significant slope, and the glitch rate doesn't trend either (p = 0.48).
- Every movement metric downstream uses clean frames only: glitches are blanked, gaps of up to 0.2 s are interpolated, and the track is smoothed with a Savitzky-Golay filter.

## 2. Set-at-Release Readiness (`readiness.py`)
**Definition.** At the moment the puck leaves the stick, how prepared is the goalie? There are six inputs:

| Component | Measure | Better is |
|---|---|---|
| Stillness | hip speed over the last 0.15 s | lower |
| Set time | time since hip speed was last ≥ 3 ft/s (capped at 1 s) | longer |
| Squareness | angle between his chest direction (normal to the shoulder line) and the puck | smaller |
| Centering | distance of his hips from the puck-to-net-centre line | smaller |
| Depth control | how far his depth is from his usual depth for that side | smaller |
| Stance control | how far his ankle width and hip height are from his session medians | smaller |

Each input is robust-z scored against his own session, clipped to ±3, and averaged with equal weights. The average is then mapped through the normal CDF, so **50 = his median shot and 84 = one SD more ready than usual**. **Intended use:** a coach sorts reps by score and watches the low ones. For example: "on these 10 reps you were still sliding when the puck was released".

**Reliability** (`readiness_reliability.csv`, `figures/readiness_components.png`):
- *Measurement (within a shot):* ICC(2,1) between the two halves of the release window. Readiness = **0.87** [0.80, 0.93]. Depth 0.99, centering 0.99, squareness 0.89, ankle width 0.88, stillness 0.80, hip height 0.78. This is optimistic, because the halves are 0.075 s apart. Against a window 0.3 s earlier the ICCs are: depth 0.92, centering 0.80, stillness 0.66, readiness 0.43, squareness 0.38, stance 0.2 to 0.3. **Stable:** depth and centering. **Noisier, partly because they genuinely change in the last 0.4 s:** squareness and stance.
- *Split-half, odd vs even shots:* session means replicate. Odd and even halves differ by at most 0.39 SD (all p > 0.1); for readiness the difference is 0.06 SD. However, an odd shot does **not** predict the next even shot (readiness r = −0.23 [−0.54, 0.08], stillness r = 0.04). So readiness is a **rep-level** measure of that moment, not a stable trait carried from shot to shot.
- *Validity check:* the hip-line and shoulder-line versions of squareness barely agree (ICC 0.01; hips read about 21° off-square, shoulders 7°). Squareness is therefore defined from the shoulders, which matches how coaches judge it. Set time depends somewhat on the 3 ft/s threshold: the 2.5 and 3.5 ft/s versions agree with Spearman 0.79.
- On-net and off-target shots have the same mean readiness (49 vs 50). The score describes the goalie, not the shot.

## 3. Fatigue: done properly (`fatigue.py`)
Shots 1 to 41 are all from the right and 42 to 81 all from the left, so shot order and side correlate at r = 0.87. Each feature is modelled as `feature ~ shot_seq + side + shot speed + shot distance + skeleton scale (drift)` with HC3 robust SEs, plus a version with separate slopes per side. Results are reported per 40 shots (about half the session), with Benjamini-Hochberg q-values across the 10 features.

- **Raw** trends look like a story: peak lateral hip speed −0.27 ft/s (p = 0.02), butterfly drop 0.05 s earlier (p < 0.001), depth −0.54 ft (p = 0.02), recovery 0.58 s *faster* (p = 0.02).
- **Adjusted**, every one of these shrinks and loses significance. Examples: lateral speed −0.20 SD [−0.95, +0.56]; drop timing −0.26 SD [−1.06, +0.54]; recovery −0.11 SD [−0.88, +0.66]; jerk −0.19 SD [−1.04, +0.65]; readiness +0.06 SD [−0.75, +0.86]. All q ≥ 0.82, and no side-by-order interaction (all p ≥ 0.17). The results are the same with the drift covariate removed. (`figures/fatigue_trends.png`)

**One honest sentence:** *the raw changes over the session are explained by the switch in shot side and shot mix, and after accounting for that and for tracking drift there is no evidence of within-session fatigue. The data are too few to rule out a moderate change (up to about ±1 SD over 40 shots).*

The same question for the entry's own measures (readiness, push, time to set, set rate, net given away), with pass width held fixed, is in [practice_trend.md](practice_trend.md). There the bounds are tighter for the outcomes that matter: no room for his set rate to fall or for more net given away over a block.

## 4. Likely judge questions
1. **"Isn't the session trend just fatigue?"** The raw trends are real, but they line up with the switch from right-side to left-side shots at shot 42. Within each side the slopes are flat, and no adjusted effect survives. The recovery time actually got *faster*, which is the opposite of fatigue.
2. **"How do you know it's not tracking error?"** Bone lengths act as a built-in ruler. We remove frames where a bone changes length (2.3% of joint-frames), and we show that skeleton scale doesn't drift over the session (CI ±0.5% per 10 shots). The fatigue models also include the drift as a covariate.
3. **"Is Readiness reliable?"** As a *measurement* it is (within-shot ICC 0.87; depth and centering above 0.9 even 0.3 s apart), and the session average replicates across odd and even halves. It doesn't predict the next shot, so it is a per-rep diagnostic, not a player rating. Squareness and stance are the noisy parts.
4. **"Why equal weights, and does it generalise?"** Equal weights on robust z-scores are transparent and have no fitted parameters to overfit with 73 shots. Every component is also reported separately. The score is benchmarked to *this* goalie, so comparing goalies would need data on more goalies and probably outcome-based weights. With one goalie and one session we cannot make claims about goalies in general.
