# Eyes and the slide

Two questions from a goalie coach after watching the clips:

1. Does his head get to the shooter before he pushes? Coaches teach "eyes first, then the feet". A goalie who pushes before he has found the shooter tends to slide to the wrong spot.
2. When he's late, do shooters beat him by going back against his slide?

Code: [eyes_and_slide.py](../../src/creasegis/eyes_and_slide.py). Per-shot values: [eyes_and_slide.csv](../../data/derived/eyes_and_slide.csv). Tests: [eyes_and_slide_tests.csv](eyes_and_slide_tests.csv).

## How it's measured

**Where his head points.** The direction from the midpoint of his ears to his nose, flat on the ice. The head joints had no tracking glitches in the quality audit. The eye joints sit too close to the nose to give a direction of their own (about a third of an inch apart when seen from above), so they aren't used. Using the ear midpoint to the eye midpoint instead gives the same answer within about 2°.

**Head on the shooter.** The first time after the pass starts that his head points within 10° of the spot the shot is taken from. With 5° it's 0.57 s, with 15° it's 0.43 s.

**Head turn start.** The first time his head has turned 10° from where it pointed when the pass started. **Push start** is `first_push_s` from Beat the Pass (his hips reach 3 ft/s).

**Sliding at release.** His hips are moving sideways at 1 ft/s or more at the release, or moved 0.15 ft sideways in the last 0.3 s. 48 of 73 reps. The **short side** is the post on the shooter's side. A shot goes **behind his slide** when it crosses the goal line on the side he's moving away from, measured from his hips.

## Results

**His eyes are early.** His head is on the shooter a median 0.48 s into the pass. The puck gets to the shooter at 1.03 s. He's on the shooter first on 72 of 73 reps. At that moment the puck is still a median 34° away from the shooter as he sees it, so he isn't just following the puck across. By the shot his head is a median 5° off the shooter.

**Head and push.** The head starts to turn a median 0.12 s before the push, on 48 of the 69 reps where he pushed. It reaches the shooter about 0.05 s before his shoulders do.

**It doesn't explain being late.** He was set in time on 34 of 48 reps (71%) when the head turned first and 13 of 21 (62%) when the push came first. In a logistic model of being set with release time and how far the pass moved across his view, head-first is far from significant (p = 0.74). Other ways of timing the head (turn start alone, time on the shooter) don't predict it either. His read is already early, so the time he loses on late reps is lost in the move, not the read.

**Late reps went short side, not back against the slide.** When he's sliding at the shot, he's heading for the short-side post on 46 of 48 reps. Most of those shots went behind him anyway (39 of 48). But late reps went short side more often than set reps:

| | Late | Set | p (Fisher) |
|---|---|---|---|
| Shot to the short side, all shots | 14 of 23 | 17 of 50 | 0.04 |
| Shot to the short side, on net only | 10 of 14 | 10 of 25 | 0.10 |
| Sliding at the shot: shot ahead of his slide | 7 of 17 | 2 of 31 | 0.006 |

So the shooters didn't punish late reps by going back against the slide. They went to the side he hadn't covered yet.

## How far to trust it

The head results are solid: they hold with or without smoothing, with eye or nose points, and at 5° to 15° thresholds.

The short-side result is a lean, not a rule:

- It's no longer clear on shots that hit the net (p = 0.10), and 9 of the 23 late shots missed.
- On late reps his hips are further off the puck line toward the far post (median 0.31 ft against 0.12 ft), which leaves the short side open by itself. With that offset in the model, the late effect drops to p = 0.16.
- Dropping the two shots that crossed within 3 in of the middle of the net, or using stricter rules for "sliding", moves the p-values to about 0.07 to 0.11.
- These are practice shooters, who may not be reading him at all.

What does hold either way: when he's late, the net he gives away is on the short side (a median 146 sq in more than his ideal spot on the short side, 63 sq in less on the far side, from `gap_near_*` and `gap_far_*` in shot_report.csv), and the shots in this practice went there.
