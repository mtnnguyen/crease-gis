# Late to the Party: Shot Difficulty

**Research area: Shot Difficulty** (Stathletes Big Data Cup 2027)

How much harder a shot gets when the goalie arrives late from the pass. Goalie positioning analysis for coaches, built with GIS methods on 3D goalie and puck tracking. The code lives in the `creasegis` package.

**Live app: [crease-gis.vercel.app](https://crease-gis.vercel.app)**

Every shot in the data is the same play: the puck starts below the goal line, goes out to a shooter in the slot, and gets shot. The question a goalie coach asks about that play is whether the goalie beat the pass: was he set on the angle, at good depth, before the release? This project measures that for every rep, works out what it cost him when he wasn't, and turns it into a scouting report and a web app a coach can use to pick the clips to review.

![Coach app: shot map, 3D replay and shooter's-eye view](app/screenshots/desktop.jpg)

## Findings for goalie P0001

One practice (6 Aug 2026), 73 shots with a clean release. This is a practice drill with no screens, no rebounds and no back-door option, so the goalie has one pass and one shot to deal with on every rep. The findings are about how he handles that read, not about game saves. Net sizes are given against a blocker face (8 by 15 in, 120 in²) and the whole net (6 by 4 ft, 3,456 in²).

1. **He loses the long pass into the slot.** On passes 15 ft or more across he is set at the release on 46% of reps, against 82% on shorter passes (p = 0.003). Each extra foot of pass width cuts his Beat the Pass margin by 0.027 s; most long passes also end in the inner slot, so the two go together. He reads long passes as fast as short ones; the time goes in the push.
2. **When he misses the angle, he slides past it and opens the short side.** He stops 1.8 in past the line toward the far post on average, and 14 of his 17 reps more than 1 degree off went past it on that side. On those 14 reps the short side opened by about two and a half blocker faces (296 in²) while he covered about one more on the far side, a net loss of about 1.3 blocker faces (156 in²). Across all reps he gives away 47 in² per shot, under half a blocker face, and almost all of it is the angle. This pulls against finding 1: on his harder pushes he slides about 2 to 3 in past the line, against half an inch on his softest third (difference 2.0 in, 95% CI 0.6 to 3.5). A harder push only helps if he still stops on the line, so the drills score a full push and a clean stop together. Set against his own reps on nearly the same pass, his late reps don't start the push later or push softer; what changes is how far past the line he stops (Spearman 0.62 with the extra net, adjusted p = 0.001). On all 23 reps where he wasn't set in time, one of the five most similar passes was one he beat ([own_best.md](reports/methods/own_best.md)).
3. **He plays deeper on his blocker side. Is that on purpose?** For the same look he stops about 10 in closer to his goal line on the blocker side than on the glove side, worth about half a blocker face (67 in²) of net per shot. Plenty of goalies play deeper on plays from below the goal line to guard the pass across, so this is a question for him and his coach rather than a mistake. Side and first half of practice are also the same thing in this session.
4. **Being late costs him net.** On the 9 reps where he was still sliding at the release he gave away about a blocker face (132 in²), against 17 in² when set. On shots on net he also has less time to react when he isn't set (0.15 s vs 0.22 s, counting every rep he wasn't set, not only the sliding ones), though about half of that gap is because late reps are closer shots.

**What he does well: he is patient.** Both knees were already down at the release on only 4 of 73 reps (2 to 8 if the cut-off moves an inch either way). He typically drops about 0.12 s after the puck leaves the stick, so he isn't guessing and going down early.

The drills, example shots and every test are in [reports/coach_findings.md](reports/coach_findings.md). The one-page version for a coach is [reports/scouting_report.pdf](reports/scouting_report.pdf). The written entry (five pages) is [reports/paper.pdf](reports/paper.pdf), built from [reports/paper.html](reports/paper.html).

## Methods

- **Viewshed (net open).** The goalie's body is built from the 19 tracked keypoints plus padded equipment sizes, and its shadow is cast from the puck onto the goal line. What's left of the 6 by 4 ft net is what the shooter can see. The same idea was proposed as net visibility by [Iaboni et al. (LINHAC 2025)](https://doi.org/10.3384/ecp214004) from NHL puck and player tracking plus video for one game; here it is computed for every rep from 3D pose. [viewshed.md](reports/methods/viewshed.md)
- **Ideal-self ghost (net given away).** His exact pose at release is moved onto the line from the puck to the centre of the net at his usual depth for that look. The difference in open net is split into angle and depth with Shapley values. Because it's his own body and stance, the number reflects his position and not his size or the shot angle. [positioning.md](reports/methods/positioning.md)
- **Beat the Pass timing.** Set means hips under 3 ft/s and within 1 degree of the angle line until the release. The margin is the time between getting set and the shot.
- **Time budget (movement efficiency).** Each rep's time from the pass to being set is split into the read (until his hips move) and the push, and the push is compared with his own best possible time to the ideal spot, from his top speed and peak acceleration. He reads long and short passes equally fast (about 0.33 s); his push runs at a median 63% of his best ([time_budget.py](src/creasegis/time_budget.py)).
- **Can he get there in time?** Each pass gets two clocks: the time the play gives him (pass to release) and the time he needs to read it, push, slide and stop on the ideal spot, from his own read times, push, stop and top hip speed in this practice, at his best and at his usual pace. No pass was out of reach for his best push, and 70 of 73 were in reach at his usual pace. The 9 reps where he was still sliding had almost no time to spare (median 0.06 s); the 14 where he stopped off the angle line had plenty (0.69 s), so those are about where he stopped, not when. Wide passes don't come faster, they need more travel: his spare time drops from 0.57 s to 0.33 s. [in_time.md](reports/methods/in_time.md)
- **Expected ready (model).** A small Bayesian logistic regression gives, for every shot, how often he is set in time on a pass that wide, fitted on his other shots. Each extra foot of pass width multiplies his odds of being set by 0.88 (90% interval 0.81 to 0.95). It beats a no-skill baseline on held-out shots (AUC 0.67), and the app uses it to flag hard passes he beat and easy ones he didn't, and charts the curve with every shot on it. Time to shoot and shot side were tested and dropped. [expected_ready.md](reports/methods/expected_ready.md)
- **Expected cost per pass (shot difficulty).** The expected ready chance is combined with how much more net he gives away when he isn't set (96 in², 90% interval 43 to 156), so every pass gets the net we'd expect it to cost him. Through late setups a 20 ft pass costs him about 49 in², against 13 on a 5 ft pass; over the practice that's 30 of the 47 in² he gave away per shot. It rates how hard a pass is, but can't call single reps: on held-out shots it is no better than his average gap. The app charts it and lists the reps that gave away the most beyond what the pass explains. [expected_cost.md](reports/methods/expected_cost.md)
- **How many shots does it take?** Each number is redrawn from his shots at every count up to 400, and the model is refitted on simulated shots, to see how fast the ranges narrow. One practice (about 70 shots) pins any goalie's set rate to within 10 points and his net given away per shot to within a quarter blocker face. Telling two goalies 15 points apart in set rate takes about 136 shots each, and pinning down what being late costs takes about 250. The model had about an 80% chance of finding the wide-pass effect in 73 shots; about 90 make it 9 in 10, and a goalie half as affected would need about 340. Four or five practices of this drill would cover everything in the entry. [shots_needed.md](reports/methods/shots_needed.md)
- **Getis-Ord Gi\* hot spots.** The same hot-spot statistic used for crime and disease maps, applied to shooter release points, finds where on the ice he is consistently late or exposed.
- **Isochrones (Reaction Margin).** Travel-time zones in the save plane, from his own measured movement speeds, give how much time he had to spare on each shot. [reachability.md](reports/methods/reachability.md)
- **Tracking quality, readiness and fatigue.** Glitch frames are flagged from body segments that should stay a constant length. There is no sign of fatigue once shot side and shot mix are accounted for. [stats.md](reports/methods/stats.md)
- **Coach checks.** [coach_checks.py](src/creasegis/coach_checks.py) answers three questions from a goalie coach's read of the findings: whether harder pushes carry him further past the line, how much of the net he opens on the short side when he does, and whether he is already down at the release. Results: `reports/methods/coach_checks.csv`.
- **Change over the practice.** Readiness, push speed, time to get set, set rate and net given away are each fitted against shot order with side and pass width held fixed. Nothing got worse: the data allow at most a 9-point readiness drop over a 40-shot block and no drop in set rate. He was sharpest late in the glove block (set on 12 of 13), when the shooters were also shooting from further out; none of the trends clears a correction for testing five measures. [practice_trend.md](reports/methods/practice_trend.md)
- **His best rep on a similar pass.** Every rep is set against the five reps where the shooters gave him nearly the same look: same side, shot from about the same spot (median 3.5 ft away), a pass about as wide (2 ft) and about as much time (0.18 s), matched on the puck alone. On every one of his 23 late reps he beat at least one of those five, so the bar is a rep he has already made in the same drill. With the pass held fixed, the reps that cost him net are the ones where he stopped further past the puck line (Spearman 0.62 with the extra net, adjusted p = 0.001); a later push or a softer one shows no clear link. The replay can draw that best rep beside him on the same clock from the pass. [own_best.md](reports/methods/own_best.md)
- **Robustness.** [robustness.py](src/creasegis/robustness.py) rechecks the shot-line validation, shot distance behind findings 1 and 4, depth against a fixed standard, the over-slide under a tracking offset, Gi* with false-discovery-rate correction, release-frame stability and whether the ideal spot was reachable (it was, on every rep). Results: `reports/methods/robustness.csv`.
- **Open net in goals.** Each rep's open net is turned into a scoring chance by simulating shots spread the way this drill's shooters actually shot. Being still sliding costs 1.5 more scoring chances per 100 shots (95% CI 0.4 to 2.6), and up to 4.5 if shooters aim at the biggest hole. When he is set, his position costs almost nothing. [goals.md](reports/methods/goals.md)
- **Time-split check.** Each side's block of shots is split into early and late halves, so both halves hold both sides, and every finding is retested on the late shots with tests fixed in advance. All five point the same way in both halves. Long passes, the over-slide and the blocker-side depth hold on the late shots alone (p ≤ 0.004). The expected ready model, fitted on early shots only, ranks the late ones with AUC 0.83. The cost of being late has only 4 still-sliding reps in the late half, too few to test. [time_split.md](reports/methods/time_split.md)
- **Against published research.** His numbers next to published ones, only where they measure about the same thing. Every pass in this drill is the behind-the-net pass, which NHL trackers find is shot at 15.0% against 8.6% for all forecheck shots in the 2025 playoffs (6.73% in the older Passing Project data). Public NHL data has no goalie position, so his tracking shows one way that pass hurts a goalie (finding 1). No pass crosses the middle, so royal road numbers don't apply. His shooters' median shot (92 ft/s) is as fast as the varsity and pro shooters in a published goalie lab study (at least 91 ft/s). The only published goalie sideways speed we found is a butterfly slide by one goalie on synthetic ice, so his upright push (4.4 ft/s from push to set) is shown for scale, not ranked. Gaze and butterfly drop studies measure things this data can't. [benchmarks.md](reports/methods/benchmarks.md)
- **SQL warehouse.** Shots, frames and joints are loaded into DuckDB with views for goalie centre, stance, release snapshots and segment lengths ([01_views.sql](sql/01_views.sql)). The per-shot results load into the same database, and coach views on them ([02_coach.sql](sql/02_coach.sql)) give the set rate by pass width, how each rep ended (set, still moving or stopped off the line) and the clip lists in the scouting report.

## Run it

Python 3.11+.

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m creasegis.pipeline
```

That downloads the SPL data (about 50 MB) into `data/raw/` if it isn't there, then runs every step in order, in about a minute. To rerun from a later step: `python -m creasegis.pipeline --from coach_report`. The PDF step needs Playwright (`pip install playwright && playwright install chromium`); without it you still get the HTML version.

### Coach app

A static site in `app/` with no build step.

```bash
cd app && python -m http.server 8000   # then open http://localhost:8000
```

In the 3D replay the goalie is drawn in full gear (mask, jersey, pads, skates, blocker, catching glove, stick) hung off his tracked joints, sized like the net-open analysis. The replay keeps every other tracked frame, so on a save the puck path is rebuilt through the point where the full-rate tracking shows it turning (`contact.py`); without that the puck would turn a foot or so before it reached him. The gear is drawn to regulation size around tracked joints, so on some saves that turn sits a few inches inside the drawn blocker, glove or pad, or a few inches short of it. When the puck's incoming path meets the drawn gear within 1.5 ft before the tracked turn (or 0.5 ft after it), the turn is moved to the gear's face and the puck's positions just after it are shifted the same amount, fading back to the tracked path within 0.2 s. That applies to 23 of the 40 saves; the other 17 are shown as tracked. The gear that is struck gives an inch or two, and a puck that comes off it in the air tumbles. The stick isn't tracked: on low saves near his feet the blade is drawn through that contact point. The shooter wasn't tracked, so he is animated from the puck's path. Three things come from the data: where the pass reaches his blade, how fast he moves while he has the puck (catch to release) and where he releases it. The rest is drawn to fit them: he skates into the spot with a few strides and arrives moving the way the carry shows, glides as he turns his shoulders to the net, shoots, then drifts on with his momentum. The route he skates in on is made up, and so is his hand: the data doesn't say which way he shoots, so he is drawn as a left-handed shot on every rep. The shot follows how long he held the puck: a one-timer (released within 0.1 s of the catch) is a short slap-shot swing wound up before the pass arrives, a quick release (within 0.4 s) is a snap shot, and anything longer is a wrist shot with the puck dragged back beside the back skate. In each the hands lead the blade, the shaft bends before the release, the weight moves onto the front leg and the follow-through finishes at the height the shot went. On two reps (S0051, S0080) the puck covers more ground between the catch and the release than a skater could, so he is held to 25 ft/s and the blade isn't on the puck at the catch.

Deploy on Vercel by importing the repo at [vercel.com/new](https://vercel.com/new) and clicking Deploy: `vercel.json` already sets `app/` as the output directory with no build step, so keep the default settings. Every push to `main` redeploys the site. Keyboard: space plays or pauses, the arrow keys step frames, and j and k move between shots.

## Repository layout

| Path | What it is |
|---|---|
| `src/creasegis/load.py`, `events.py` | Load the shot files; detect the catch, release and 3D shot line |
| `src/creasegis/viewshed.py` | Net open from the shooter's view |
| `src/creasegis/positioning.py` | Ideal-self ghost and the angle and depth split |
| `src/creasegis/beat_the_pass.py` | Pass timing, set moment, move pattern and Shot Threat |
| `src/creasegis/hotspots.py` | Getis-Ord Gi\* |
| `src/creasegis/reachability.py` | Capability curves, isochrones and Reaction Margin |
| `src/creasegis/quality.py`, `readiness.py`, `fatigue.py` | Tracking audit, readiness score, within-practice change |
| `src/creasegis/in_time.py` | Can he get there in time: puck clock against his clock for every pass |
| `src/creasegis/expected_ready.py` | Expected ready model: chance he is set in time given the pass |
| `src/creasegis/expected_cost.py` | Expected cost per pass: net a pass is expected to cost him, against what it did |
| `src/creasegis/shots_needed.py` | How sure each number is after n shots, and how many shots it takes to rate a goalie |
| `src/creasegis/goals.py` | Open net turned into a scoring chance per rep |
| `src/creasegis/coach_checks.py` | Push vs stop, short side, and whether he goes down early |
| `src/creasegis/time_split.py` | Retests the findings on late-practice shots |
| `src/creasegis/practice_trend.py` | Change over the practice with pass width held fixed |
| `src/creasegis/own_best.py` | Each rep against his best and his usual on the most similar passes |
| `src/creasegis/benchmarks.py` | His numbers next to published research (sources in `reports/methods/published_numbers.csv`) |
| `src/creasegis/coach_report.py` | Builds `data/derived/shot_report.csv` and the findings tests |
| `src/creasegis/scouting_report.py` | One-page report for the coach |
| `src/creasegis/pipeline.py` | Runs everything in order |
| `sql/` | DuckDB views |
| `data/derived/` | Per-shot results; column guide in `shot_report_columns.md` |
| `reports/` | Findings, scouting report, methods notes and figures |
| `app/` | Coach web app (`js/app.js` entry, `js/core/` data and metrics, `js/views/` map, replay and net view) |
| `docs/architecture.md` | How the layers fit together, from raw data to the app |
| `docs/presentation.md` | Three-minute talk, demo path and likely judge questions |
| `reports/paper.html`, `paper.pdf` | The written entry; print the HTML to PDF on Letter paper to rebuild it |

## Limits

One goalie, one practice, one drill, and no goal or save outcomes, so cost is measured in open net and reaction time. It is a practice drill with no screens, no rebounds and no back-door pass, so it says how he handles one clean pass and shot, not how he plays a game. Glove-side shots were the first half of the practice, so side and time can't be fully separated. Equipment sizes are assumed; the ranking of reps holds when every pad and glove is 20% bigger or smaller. Puck and goalie come from separate tracking systems, and anything that depends on an inch of alignment between them is flagged in the findings.

## Data

Data from the [Sport Performance Lab Open Data](https://github.com/Sport-Performance-Lab/SPL-Open-Data) repository, released for the Stathletes Big Data Cup 2027 under CC BY-NC-SA 4.0. The data is not redistributed here, and results derived from it are shared under the same license. See [DATA_LICENSE.md](DATA_LICENSE.md). Not endorsed by SPL or Stathletes.

The downloaded files match SPL's byte for byte, and no other data goes into the analysis. A few published numbers are shown next to his for comparison only ([benchmarks.md](reports/methods/benchmarks.md)). What on the site is measured, what is worked out from it, and what is only drawn for the replay is listed in [data_sources.md](reports/methods/data_sources.md).

The scouting report ships with the Archivo font (reports/fonts, SIL Open Font License; see [OFL.txt](reports/fonts/OFL.txt)) so the PDF renders the same offline.
