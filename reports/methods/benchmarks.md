# How he compares to published research

Where his numbers sit next to published ones, and which comparisons are fair. Published numbers are only put next to his. None of them feeds a model or a finding.

Code: [benchmarks.py](../../src/creasegis/benchmarks.py). Results: [benchmarks.csv](benchmarks.csv). Published numbers, each with its source and link: [published_numbers.csv](published_numbers.csv).

Each comparison is labelled:

- **Same measure**: both sides measure about the same thing in about the same way.
- **For scale**: a related number from a different move or setting. It gives a sense of size and doesn't rank him.
- **Context**: a number about the game, not about this goalie.
- **Not compared**: published work exists, but this data can't measure the same thing.

## His drill and NHL pass research

**This drill is the behind-the-net pass.** On 65 of 73 reps the pass starts below the goal line, and on the rest it starts within a few feet above it. The puck starts a median 26.5 ft out to the side, in the corner, and goes to a shooter on the same side of the net. No pass in the practice crosses the middle of the ice in front of the net (0 of 73).

NHL trackers rate that pass among the most dangerous in hockey:

| | Shooting % | Data |
|---|---|---|
| After a pass from behind the net | 15.0% | 2025 playoffs, 5v5, shots off the forecheck ([Sznajder 2025](https://allthreezones.substack.com/p/the-other-55)) |
| All shots off the forecheck | 8.6% | same |
| After a pass from below the goal line | 6.73% | Passing Project, NHL 5v5, second only to royal road passes ([Lukan 2021](https://www.nhl.com/kraken/news/analytics-with-alison-dangerous-passes-327627898), reporting Alan Wells's analysis of Ryan Stimson's data) |
| After a royal road (cross-slot) pass | 15.5% | same |
| No pass and no rebound | 4.1% | NHL 5v5, four seasons ([Sznajder 2021](https://allthreezones.substack.com/p/passing-project-revisited)) |

The two samples don't agree on how dangerous the behind-the-net pass is (15.0% in the 2025 playoffs, 6.73% in the Passing Project). They come from different seasons, a different mix of game situations and different people tracking. Both put it well above shots with no pass. All of these are hand-tracked by analysts and published on the web, not in peer-reviewed journals.

**What his data adds.** None of these numbers can say why the pass is dangerous, because public NHL data has no goalie position ([Lukan 2021](https://www.nhl.com/kraken/news/seattle-kraken-analytics-with-alison-expected-goal-models-328756620)). This data does. On behind-the-net passes that go 15 ft or more across he is set at the release on 13 of 28 reps (46%), against 37 of 45 (82%) on shorter ones (finding 1). That fits the trackers' numbers, but it is one goalie in a practice, so it shows a way the pass can hurt a goalie, not that this is why NHL shooters score on it.

**What it can't say.** Royal road numbers don't describe this drill, because no pass in it crosses the middle. And with no goals or saves in the data, we can't put a shooting percentage for this drill next to the NHL ones.

## Him against published goalie numbers

| | Him | Published | Label |
|---|---|---|---|
| Shot speed, median | 92 ft/s (middle half 81 to 97) | at least 91 ft/s | Same measure |
| Sideways speed, start of push to set, median | 4.4 ft/s (middle half 3.0 to 6.2, 47 reps) | 3.1 to 3.3 ft/s, butterfly slide | For scale |
| Lateral moves | 69 in this practice | 39.7 per NHL game | Context |
| Butterfly drop speed | | 6.8 ft/s | Not compared |
| Gaze before the shot | | eye-tracker studies | Not compared |

**Shot speed: his shooters shoot about as hard as shooters in a lab study.** In [Panchuk, Vickers and Hopkins (2017)](https://doi.org/10.1080/17461391.2016.1156160), varsity and professional shooters' wrist shots from 10 m took 361 ms to reach eight university goalies. That is at least 91 ft/s on average. The shots were aimed at deflection boards beside the goalie, so they travelled a little over 10 m and were a little faster than that. The shots in this practice have a median of 92 ft/s. So the drill's shots aren't soft.

**Sideways speed: for scale only.** The only published goalie sideways speed we found is a butterfly slide: 0.94 to 1.01 m/s (3.1 to 3.3 ft/s) on average, depending on the skate blade setup, for one goalie with professional experience on synthetic ice ([Dunne, Holmes and Lockwood 2022](https://doi.org/10.3390/sports10060096)). He crosses upright with a push, hips under him, so it isn't the same move, and his number is measured at the hips, theirs at markers on the thighs. We found no published speed for an upright T-push or shuffle.

**Lateral moves: context.** [Bell, Snydmiller and Game (2008)](https://doi.org/10.1123/ijspp.3.1.80) counted 39.7 lateral movements per game from video of 24 NHL goalies. In this one practice his hips ended a foot or more from where they started on 69 of 73 reps. Their definition of a lateral movement isn't the same as ours, so read this only as: the drill packs a lot of crease-to-angle movement into one session.

**Butterfly drop: not compared.** Dunne et al. measured the drop from a full ready stance until the pads are flat: 2.07 m/s (6.8 ft/s) on average with the fastest setup. Here he is already sunk through his move by the release (hips about 1.6 ft off the ice), and his hips drop only another 2.4 in (median) before both knees are down. There is no full-stance drop to time.

**Gaze: not compared.** Goalie studies of where the eyes go before a shot, such as [Laukkanen et al. (2026)](https://doi.org/10.1007/s11332-026-01774-x) and Panchuk et al., use eye-tracking glasses. This data has head direction only ([eyes_and_slide.md](eyes_and_slide.md)), which isn't where the eyes look.

## Read with care

- One goalie, one practice. The published numbers come from other goalies, rinks and methods. None of these comparisons ranks him against other goalies.
- The goalie research we found is thin. The closest movement study is a case study of one goalie. If a study with T-push or shuffle speeds turns up, it belongs in `published_numbers.csv`.

## Sources checked and not used

- Steve Valiquette's royal road work ([The Hockey News, 2015](https://www.thehockeynews.com/blog/whats-the-next-dimension-of-analytics-former-nhl-goalie-steve-valiquette-knows/)): the idea behind the NHL numbers above, but the figures are reported second-hand and the drill has no royal road passes.
- Evans et al. (2022), butterfly torso acceleration on and off the ice: measured with a torso sensor, not comparable to joint tracking.
- Hilding (2025), expected goals in HockeyAllsvenskan: event data with no goalie positions, so nothing to put next to his numbers.
