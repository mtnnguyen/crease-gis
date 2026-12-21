# Beat the Pass: findings for the goalie coach

One goalie, one practice (6 Aug 2026), 73 shots with a clean release. Every rep is the same play: a pass from below the goal line out to a shooter in the slot, then a shot. The question for each rep is whether he beat the pass (set on the shooter's angle, square and at good depth before the release) and what it cost him when he didn't.

This is a practice drill. There are no screens, no rebounds and no back-door option, and the shooter shoots off the one pass every time. That makes the reps clean to compare, but it also means these are findings about how he handles one read, not how he plays a game.

How to read the numbers:

- Set means his hips have slowed under 3 ft/s and he is within 1 degree of the line from the puck to the centre of the net, and he stays that way until the release.
- Net given away is the part of the net the shooter can see at release that the same goalie would have covered if he had been exactly on the angle line at his usual depth for that shot. Same body, same stance; only his spot changes. The whole net is 3,456 in². To give a feel for the sizes, a blocker face (8 by 15 in) is 120 in², so 47 in² is under half a blocker and 132 in² is about one.
- 95% CIs are bootstrap intervals and p-values are two-sided permutation tests unless noted. All numbers come from `data/derived/shot_report.csv` and `reports/methods/finding_tests.csv`.
- Findings 1 to 4 were retested on the later shots of the practice alone. All point the same way, and 1, 2 and 3 hold on their own there; see [time_split.md](methods/time_split.md).
- In scoring chances: being still sliding at the release costs 1.5 to 4.5 more chances per 100 shots; when he is set, his position costs almost nothing. See [goals.md](methods/goals.md).

## 1. He loses the long pass into the slot

When the pass travels 15 ft or more across to a shooter between the dots, he is set at the release on less than half the reps.

- Set at release: 46% on long passes (n = 28) vs 82% on shorter ones (n = 45). Difference 36 points (95% CI 13 to 59), p = 0.003.
- Set before the shooter even has the puck: 29% vs 71% (p < 0.001).
- Time set before the shot: 0.04 s on long passes vs 0.40 s (difference 0.37 s, CI 0.19 to 0.52, p = 0.001). Every extra foot the pass travels across cuts his Beat the Pass margin by 0.027 s (CI 0.015 to 0.039, with one-timers held fixed).
- It happens on one-timers (43% vs 86% set, p = 0.009) and to a lesser degree on catch-and-shoot (50% vs 79%, p = 0.08).
- The long-pass misses come two ways: still sliding when the puck leaves (8 reps) or stopped off the line (7, six of them past it toward the far post). On shorter passes he is still moving on only 1 rep, so speed to the spot is a long-pass problem and stopping on the line is an every-pass problem (finding 2).
- The hot spot map puts 18 reps in a significant "pass beats him" cluster (one-sided p < 0.05; 17 of the 18 survive a false-discovery-rate correction), 17 of them in the inner slot on both sides (13 to 26 ft out). He was set before the catch on 22% of those. All 18 are long passes, so the map shows where this finding happens rather than adding a separate one.
- Pass width and shot location move together in this drill: 21 of the 28 long passes end in the inner slot, against 3 of the 45 shorter ones. With shot distance held fixed, the margin slope falls to 0.011 s per ft (p = 0.06), so read this as passes into the inner slot, not width alone.
- The gap is clearest on the glove side (38% vs 88% set, p = 0.003) and smaller on the blocker side (53% vs 75%, p = 0.28). It holds for any cut-off from 12 to 18 ft (23 to 39 points, all p < 0.05).
- It isn't the read. His hips start moving 0.32 s after the pass on long passes and 0.34 s on shorter ones (p = 0.65). The time goes in the push: the ideal spot is 3.7 ft away on long passes against 2.5 ft, and his push runs at a median 63% of his own best possible time on both (`time_budget.py`). As a what-if, at 80% he would have been set in time on 13 of the 15 long-pass reps he lost. That only helps if he can still stop on the line, and right now his harder pushes carry him further past it (finding 2).
- The effect shows up in odd and even shots separately (28 and 47 points) and under every threshold we tried (29 to 44 points).

Shots to watch (from `clips_still_moving` in `sql/02_coach.sql`): S0003 (glove side, 13 ft out after an 18 ft pass, still sliding at 3.4 ft/s when the puck leaves, 490 in² given away), S0078 (blocker side, one-timer from the inner slot after a 17 ft pass, 142 in²), S0060 (blocker side, one-timer from 25 ft after a 19 ft pass, 120 in²).

Drill: corner-to-slot T-push. Passer below the goal line, shooter between the dots 18 to 22 ft out. He starts sealed on the post. On the pass, eyes to the shooter's stick, one T-push to the top of the crease on the shooter's line, and stop before the puck gets there. Alternate sides and add one-timers once he wins most reps. Score a rep as won only if he is set before the catch and stopped on the line, not past it toward the far post: a full push and a clean stop together. The target is 7 of 10, against 29% set before the catch on these passes in this session.

## 2. When he misses the angle, he slides past it and opens the short side

Against his own usual depth, the net he leaks comes from where he stops relative to the puck line, and when he misses the line he almost always slides past it toward the far post. That leaves the short side open, which is the hole a coach cares about most.

- Average per shot: he gives away 47 in² (CI 20 to 74). The angle accounts for 44 in² of it (CI 17 to 74) and depth for 3 in² (CI minus 13 to 19). Depth is judged against his own average here, so its part sits near zero by construction; against a fixed top-of-crease standard, depth adds 32 in² per shot.
- Being a little off is free and being a lot off is expensive. Within 0.5 degrees (27 reps) the angle part is about 0. At 0.5 to 1 degree (29 reps) it is 13 in² (median). At 1 to 2 degrees (12 reps) it is 92 in², and past 2 degrees (5 reps) it is 271 in².
- The 17 reps that were more than 1 degree off produced 66% of all the net he gave away on the angle.
- Where the hole opens: on the 14 reps where he stopped more than 1 degree past the line, the short side opened by 296 in² (95% CI 208 to 387), about two and a half blocker faces, while he covered 140 in² more on the far side. Net, those reps gave away 156 in², about 1.3 blocker faces (`reports/methods/coach_checks.csv`).
- He over-slides: on average his hips stop 1.8 in past the line toward the far post (CI 1.1 to 2.5 in, both sides weighted equally). Of the 17 reps more than 1 degree off, 14 went past the line toward the far post. Ten of those 14 are on the glove side, where a tracking offset could matter (finding 3); with the offset removed, 16 of 19 still go past toward the far post. It is larger on long passes (2.4 in) than short ones (1.5 in).
- Harder pushes carry him further past the line. Splitting reps into thirds by his peak hip speed, the softest third stop 0.5 in past the line on average, the middle third 2.9 in and the hardest third 2.1 in (top two thirds against the softest: 2.0 in, CI 0.6 to 3.5). The link is weak rep to rep (Spearman 0.22), but it pulls against finding 1, where the fix is a harder push. The drills below score the push and the stop together for that reason.
- The ideal spot was within reach on every rep: the hip speed it needed from where he started was a median 2.1 ft/s (max 6.1), under the 6.4 ft/s top speed from his capability curve and well under the 8.0 ft/s best top hip speed used in [in_time.md](methods/in_time.md). The net he gives away comes from where he stops, not from how fast he can move.
- Against his own reps on nearly the same pass (same side, closest five by shot spot, pass width and time to shoot), his late reps don't start the push later or push softer than his usual; the stop is what differs (Spearman 0.62 between how far past the line and the extra net, adjusted p = 0.001). Every one of his 23 late reps has a rep he won among its five most similar, so the standard is one he already meets in the same drill ([own_best.md](methods/own_best.md)). For video, show him S0022 beside S0009: nearly the same pass, the same push start, and on S0009 he stops 3 in past the line instead of 9.5.
- One degree at the puck is about 4 in of hip position for a typical shot in this drill.
- Depth: on average he stops 0.5 ft short of the deepest spot that still keeps his skates in the crease.

Shots to watch (from `clips_over_slide`): S0022 (glove side, 2.8 degrees and 9.5 in past the line, 366 in², the hardest save of the session), S0025 (one-timer from the inner slot, 2.2 degrees past, 225 in²), S0065 (blocker side, inner slot, 2.0 degrees past, 155 in²).

Drill: angle line work with a hard stop. Lay a tape or laser line from a shooter spot to the centre of the net, starting with spots in the inner slot. He pushes from the post and has to stop with his belly button on the line, driving the lead edge into the ice so the push doesn't carry him past it. Film from behind the net. The standard is within 1 degree, about 4 in at the hips, and no misses on the far-post side, because a miss there opens the short side. Once he hits it at a comfortable speed, raise the push to game speed and keep the same standard.

## 3. He plays deeper on his blocker side. Is that on purpose?

For the same look, he stops about 10 in closer to his goal line on the blocker side than on the glove side, and in open net it costs him about half a blocker face per shot. That may be a choice. Plenty of goalies play deeper on plays that start below the goal line, so they have less ground to cover if the puck goes across. Treat this as a question to ask him, not a mistake to fix.

- Depth along the puck line, with shot distance and angle held fixed: 0.82 ft further out on the glove side (CI 0.54 to 1.09, p < 0.001).
- The side difference is worth 67 in² of net per shot (CI 40 to 92, p < 0.001).
- It is a step between the two sides, not a slide over the practice: within each side his depth doesn't trend (glove side +0.07 ft per 10 shots, p = 0.36; blocker side -0.10 ft per 10 shots, p = 0.20).

Shots to watch (from `clips_blocker_deep`): S0068 (blocker side, 25 ft, 1.3 ft deeper than his usual spot, 130 in² from depth alone), S0070 (28 ft, 1.7 ft deeper than usual, 125 in²), S0069 (1.3 ft deep and late on the pass, 120 in²).

Question for him: does he mean to play deeper on the blocker side? If it's a choice, the open net here is what it costs and he can weigh it. If it isn't, use mirror pushes: same corner-to-slot pass, alternating sides every rep, with a depth dot at his glove-side stopping spot for that shooter. On the blocker side he pushes all the way to the dot and holds it. Film from behind the net and compare the stop points side by side.

Read this one with care. Glove-side shots were shots 1 to 41 and blocker-side shots were 42 to 81, so side and time in the practice are the same thing in this data. The flat trend within each side points to the side, but only a session with alternating sides can rule out something that changed at the switch. The glove hand is also inferred (his left wrist sits higher on 90% of reps).

What we left out: the raw numbers also say he over-slides more on the glove side (3 in vs 0.5 in). We don't count that. The puck and the goalie are tracked by two separate systems, and if they were out of line by about 1.2 in across the ice, they would produce exactly this pattern. Where his skates seal each post puts the net centre within about an inch of where we assume (+0.4 in, CI -0.6 to 1.2 in), which can't rule it out. The over-slide in finding 2 is measured with both sides weighted equally, so it isn't affected.

## 4. Being late costs him net, and some reaction time

When the pass beats him he gives away more net. Part of the reaction-time cost is that late reps are closer shots.

- Still sliding at the release (9 reps, defined by speed alone, so the angle rule plays no part): 132 in² of net given away, about one blocker face, vs 17 in² when set (p = 0.002).
- On-net shots: 0.15 s of Reaction Margin when he was not set vs 0.22 s when he was (difference 0.07 s, CI 0.03 to 0.12, p = 0.003; 14 vs 25 shots). Late reps are closer shots, though, and the puck arrives 0.03 s sooner (p = 0.03). With puck travel time held fixed the gap is 0.04 s (CI minus 0.01 to 0.09, p = 0.12), and with distance and speed held fixed 0.05 s (p = 0.05).
- All late reps: 113 in² vs 17 in² (difference 96 in², CI 34 to 160, p = 0.002). Part of this is built in, because "not set" usually means "not on the line yet" (14 of the 23 late reps), which is why the still-sliding comparison is the cleaner one.
- On on-net shots, the shot line went at open net 57% of the time when he was not set vs 24% when he was (Fisher p = 0.08, 39 shots). This is a lead worth following with more data and is not proven.
- The hardest save of the session, S0022 (0.001 s to spare), was a long pass he did not beat.

Shots to watch: S0022, S0043 (shot line into open net, 0.05 s to spare), S0003 (still moving as the puck left).

Drill: delayed-release reads. Same corner-to-slot pass, but the shooter either one-times it or holds and shoots, at random. When he can't reach the line in time, he stops and gets big where he is instead of sliding through the shot. The coach checks his feet at the catch, and S0003 is the clip to show.

## Checked, and not a problem

- Patience: he doesn't go down early. Both knees were within 0.5 ft of the ice at the release on only 4 of 73 reps (2 at 0.4 ft, 8 at 0.6 ft). He typically gets down about 0.12 s after the puck leaves the stick, so he is reacting to the shot, not guessing (`reports/methods/coach_checks.csv`).

- Squareness: on 77% of reps his shoulders point a few degrees inside the shooter, toward the middle of the ice (median 7 degrees). We report squareness in degrees and keep it out of the net-given-away number, because turning a tracked skeleton as a rigid body is not how a goalie squares up.
- Movement: 57 of 73 reps are a single push. Move efficiency (straight-line distance over the path his hips actually take) averages 0.88 (CI 0.85 to 0.90), so his routes are fairly direct.
- Multiple pushes: on the 11 reps with two or more pushes he was set 0.06 s before the shot vs 0.30 s otherwise (p = 0.07). Seven of the 11 were long passes, so this overlaps finding 1. Worth watching, not proven.
- Fatigue: no change over the practice once shot side and shot mix are accounted for (`reports/methods/stats.md`).
- Release timing: net given away ranks the reps the same if the release is moved 1 or 2 frames either way (Spearman 0.99 or higher, `reports/methods/robustness.csv`).

## Limits

- One goalie, one practice, one drill. These are findings about this goalie on this day.
- It is a practice drill: no screens, no rebounds and no back-door pass. A goalie who plays a little deeper or slides a little further to cover a back-door option in a game would look worse here than he is.
- Glove side is inferred and is confounded with the first half of the session (see finding 3).
- The body is built from 19 tracked points with assumed equipment sizes. The amount of net in in² depends on those sizes, but the ranking of reps holds (Spearman 0.99 with every pad and glove 20% bigger or smaller).
- "Usual depth" is his own norm for that look. A stricter top-of-crease standard raises the depth cost to 32 in² per shot and leaves the ranking of reps similar (Spearman 0.90).
- The 3 ft/s and 1 degree thresholds for "set" are judgment calls. The long-pass effect holds from 2.5 to 3.5 ft/s and from 0.75 to 1.5 degrees (29 to 44 points), and so does the reaction-time cost in finding 4 (0.05 to 0.08 s). Findings 2 and 3 do not use these thresholds (`reports/methods/positioning_reliability.csv`).
- Puck and goalie come from two separate tracking systems. Anything that depends on an inch or two of alignment between them is flagged where it matters (finding 3).
- Net given away is stable to the exact release frame but noisy rep to rep: odd and even shots average 28 and 68 in² (p = 0.15). Read single reps with care; the session-level angle finding is the reliable part.
- The data has no goals or saves, so "cost" is measured in open net and reaction time.
- How many shots each number needs is in [shots_needed.md](methods/shots_needed.md). One practice is enough for his set rate (within 10 points) and net given away per shot, and for the long-pass effect at his strength (an 80% chance of finding it, and it was found). It is not enough to put a firm number on what being late costs (96 in², 90% range 42 to 154), which takes about three and a half practices, or to compare him with another goalie on set rate, which takes about two practices each.
