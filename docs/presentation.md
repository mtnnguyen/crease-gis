# Presenting the entry

A three-minute talk, a one-minute version, what to click on the site while talking, and the questions judges are most likely to ask with short answers. Every number here is on the live site or in `reports/`; the source is given next to the answers that lean on one file.

## Format, as far as it's known

As of 21 December 2026 the Big Data Cup page lists the awards night (Tuesday 26 January 2027, Desautels Hall, Rotman, Toronto) but no submission deadline, judging criteria, length limits or presentation format. Check [stathletes.com/big-data-cup](https://www.stathletes.com/big-data-cup/) again before writing the final version.

For reference, the 2024 edition asked for a written entry, a finalist video of at most five minutes, and a talk to a panel of sport executives. It judged on insight a GM or head coach could act on, creative ideas (including ones borrowed from other sports) and handling of large data. The talk below is built for three minutes so it fits inside a five-minute slot with time for a demo or questions.

## Three-minute talk

About 480 words, a little over three minutes at an easy pace; if time is short, drop the sentence about shot 9. Cues in brackets say what should be on screen.

**[Site open on the replay, shot 3 loaded, paused at the pass.]**

Every goalie coach has said it: beat the pass. When the puck goes from behind the net out to the slot, the goalie has to get across, stop, and be facing the shooter before the shot comes. If he's still moving, the shooter sees net.

NHL trackers already rate this pass as dangerous, but their data can't see the goalie. The Big Data Cup gave us one goalie, one practice, 73 clean reps of exactly that play, with his body tracked at 60 frames a second. So I asked a shot difficulty question from his side of the puck: how much harder does the pass make the shot?

**[Press play on shot 3.]**

For every rep I measure two things. Was he set in time, meaning stopped and on the line from the puck to the middle of the net? And how much net could the shooter see, compared with him in the same stance on his ideal spot? That second number comes from casting his body's shadow from the puck onto the net, the same way a GIS viewshed works on a map.

**[Open the first card, "A wide pass makes the shot harder".]**

Here's the answer. On passes under 15 feet across he's set 82% of the time. On longer ones, 46%. When he's set he gives away about 17 square inches. When he's still sliding, 132, which is about a whole blocker. Put those together and a 5-foot pass is expected to cost him 13 square inches of net. A 20-foot pass costs 49. That's shot difficulty the shooter didn't create. The pass did.

**[Open Findings, "Eyes and the short side".]**

The next question is why. It isn't his eyes. His head is on the shooter about half a second before the puck gets there.

**[Click the "Against his best" tab.]**

And he can do it. On all 23 reps where he wasn't set in time, one of the five most similar passes in the practice was one he beat. On the same pass, his late reps don't push later or softer. What changes is the stop: he slides past the line, which opens the short side.

**[Close Findings, open shot 22, press "Show shot 9 in the replay" and play it from behind the shooter, slow.]**

This is the hardest save of the session. An 18-foot pass, and he stops nine and a half inches past the line. The shooter sees three blockers' worth of extra net. The amber goalie is him on shot 9, nearly the same pass, set in time with no extra net.

So for a coach, it's two drills. A corner-to-slot push where the rep only counts if he's stopped before the catch. And angle-line work with a hard stop, because a harder push doesn't help if it carries him past the line.

**[Close on the practice cards.]**

What it doesn't claim: one goalie, one practice, no game outcomes. At 73 shots a model like this finds the wide-pass effect about 8 times in 10, and the site shows how many shots each number needs. The main findings held on the second half of the practice alone, and on the live site a coach can click any dot and watch that rep.

## One-minute version

For a lightning round or a video intro.

> Goalie coaches say "beat the pass". I measured it. One goalie, 73 reps of a pass from behind the net to the slot, his body tracked 60 times a second. On short passes he's set before the shot 82% of the time; on passes over 15 feet, 46%. When he's still sliding he leaves about a blocker's worth of extra net. So a 20-foot pass is expected to cost him almost four times the net a 5-foot pass does. The read isn't the problem: his eyes are on the shooter half a second early. And on every late rep he has a set rep on a near-identical pass in the same practice. What changes is the stop: when he misses, he slides past the line and opens the short side. Two drills fix that, and every rep is on the site to watch next to his best on the same look.

## Demo path

If there's time to click, this order tells the story in under a minute:

1. First card, "A wide pass makes the shot harder": the headline.
2. Shot 3 (`#S0003`): long pass, still sliding at the release, the most net given away in the session.
3. Shot 22 (`#S0022`): over-slide past the line, the hardest save. Press "Show shot 9 in the replay" in the right panel to draw his best rep on a similar pass beside it.
4. Findings, "Hard passes": the curve of his chance of being set against pass width, every rep as a dot.
5. Findings, "Shots needed": drag the slider to show how sure each number is at 73 shots and what more practices would buy.
6. The "His 10 worst" filter on the rink, to show how a coach would pick clips.

Open the site once before presenting so the 3D library is cached. The replay needs WebGL; on a locked-down laptop the rest of the site still works.

## Questions judges are likely to ask

**It's one goalie and 73 shots. Why should we believe any of it?**
Each finding was retested on only the second half of the practice, with the tests fixed before looking. All of them point the same way in both halves, and the long-pass, over-slide and depth findings hold on the late shots alone (`reports/methods/time_split.md`). The pass-width effect is 82% against 46% set (p = 0.003), and it holds for any cut-off from 12 to 18 feet. The "Shots needed" tab says how far each number can be trusted: 73 shots pins his set rate to about 59 to 77%, and a model like ours finds the wide-pass effect 81% of the time at this size (90 shots for 9 in 10). What being late costs is the loosest number: 96 sq in, but anywhere from 42 to 154 (`reports/methods/shots_needed.md`). What it can't tell you is whether this goalie plays games the same way. That's said up front on the site and in the write-up.

**Isn't pass width just shot location? Long passes end in the slot.**
Partly, yes. 21 of the 28 long passes end in the inner slot. With shot distance held fixed the timing effect gets smaller (p = 0.06), so the honest reading is "passes across into the inner slot". For a coach that's the same play to drill.

**Why measure open net instead of goals?**
The data has no goals or saves. Open net is what the goalie controls. To put it in scoring terms, `goals.py` simulates shots the way this drill's shooters actually shot: being still sliding costs 1.5 more scoring chances per 100 shots (95% CI 0.4 to 2.6), and up to 4.5 if shooters aim at the biggest hole.

**How is this different from expected goals?**
xG rates a shot from where the shooter is. This rates how much harder the pass made it for this goalie before the shot was taken. The two fit together: xG says how dangerous the spot is, this says how much of the net the play left open.

**The equipment sizes are assumed. Doesn't that change the answer?**
It changes the square inches, not the order of the reps. With every pad and glove 20% bigger or smaller, the ranking of reps holds (Spearman 0.99).

**"Set" uses 3 ft/s and 1 degree. Aren't those arbitrary?**
They're judgment calls, so they were varied: the long-pass effect holds from 2.5 to 3.5 ft/s and 0.75 to 1.5 degrees (29 to 44 percentage points). The over-slide and depth findings don't use those thresholds at all.

**Your expected-cost model is no better than the average on held-out reps. What's it for?**
Rating passes, not reps. Most of the rep-to-rep spread in open net isn't about timing, so no timing model can call a single rep. Averaged over short, middle and long passes it tracks what actually happened, and it says 30 of the 47 square inches he gives away per shot come through being late on the pass.

**How do you know which side is his glove?**
It's inferred: his left wrist sits higher at the release on 90% of reps, which is how a catching glove sits. Every glove and blocker label rests on that.

**Glove side was the first half of the practice. Isn't side mixed up with fatigue?**
Yes, side and time can't be fully separated here, which is why the time-split check splits each side's block into early and late halves. Fatigue was tested directly with side and pass width held fixed, and nothing got worse over the practice.

**Puck and goalie come from different tracking systems. How much does alignment matter?**
Anything that depends on an inch of alignment is flagged. The over-slide was rechecked with the glove-side offset removed and 16 of 19 misses still go past the line toward the far post.

**What's measured and what's drawn in the 3D replay?**
The goalie's 19 joints and the puck are measured. The gear is drawn to regulation size around the joints. The shooter wasn't tracked, so he's animated from the puck's path; his catch spot, carry speed and release point come from the data, and his skating route and handedness are drawn. The full list is in `reports/methods/data_sources.md`.

**Why call it GIS?**
Three of the tools come straight from mapping: a viewshed for open net, Getis-Ord Gi* hot spots for where on the ice he's beaten, and travel-time zones (isochrones) for how much time he had on each shot.

**Could a team use this with game data?**
Anywhere there's goalie pose tracking, yes. The pipeline needs the goalie's joints and the puck. Public NHL data doesn't include goalie pose, so today it fits practice tracking and development programs best.

**How does he compare to NHL goalies or published research?**
He can't be ranked: there's one goalie and the published numbers use other goalies and methods. The "Published research" tab puts his numbers next to published ones only where they measure about the same thing. The drill's pass is the behind-the-net pass NHL trackers rate as dangerous (7 to 15% shooting against 4% with no pass), and his shooters shoot about as hard as shooters in a lab study (median 92 ft/s against at least 91). Sources are in `reports/methods/published_numbers.csv`.

**Comparing a rep to his best is cherry-picking, isn't it?**
The best of five always looks good, so the site also shows his usual (the middle of the five similar passes) and leans on that: late reps give away 40 sq in more than his usual on the same look. Similar passes really do play alike: how often he was set on the five ranks his reps better than five random reps from the same side (AUC 0.67 against 0.47, p = 0.002). The link between stopping past the line and extra net is partly built in, because net given away depends on where he stops; the useful part is that on the same pass his bad reps don't start later or push softer (`reports/methods/own_best.md`).

**What would a coach do differently on Monday?**
Two drills from `reports/coach_findings.md`: a corner-to-slot push scored only if he's stopped on the line before the catch, and angle-line work with a hard stop. The one-page scouting report has the clips to show him.

**Did he get tired?**
No sign of it. Holding side and pass width fixed, nothing got worse over the practice; the data rule out more than a 9-point readiness drop over a 40-shot block.

**What did you find that surprised you?**
That his read is fine. His head is on the shooter about half a second before the puck arrives on 72 of 73 reps. Coaches often assume a late goalie read it late; this one reads it early, and on the same pass his late reps don't push later or softer than his good ones. They stop in the wrong place.
