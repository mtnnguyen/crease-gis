"""Can he get there in time? Puck clock against goalie clock, pass by pass.

Usage:  python -m creasegis.in_time      (after time_budget)
Writes data/derived/in_time.csv (one row per rep), reports/methods/in_time.csv
(summary numbers), reports/figures/in_time.png and app/data/in_time.json.

For every pass there are two clocks.

- Puck clock: from the pass leaving the corner to the release. That is all the
  time the play gives him. (The tighter deadline, the catch, is kept too.)
- Goalie clock: the time he needs to read the pass, push, slide across and
  stop on the ideal spot (the ghost's hips from positioning.py), counted until
  his hips drop under 3 ft/s, the same speed the set rule uses. The move is a
  straight push from a standstill: speed up at his acceleration, cap at his
  top speed, slow down at his stopping rate.

All the inputs of the goalie clock come from his own reps in this practice:
how long he takes to read the pass (time_budget.py) and, from the tracked
hips between the pass and the release, his top hip speed, his hardest push
(acceleration up to the top speed) and his hardest stop (slowing after it).
Two versions of the clock:

- his best: fast read (10th percentile), hard push, hard stop and top speed
  (90th percentile of his reps)
- his usual: medians of the same

Each pass is then:
- out of reach  : the puck clock is shorter than his best clock
- only at his best : enough time for his best, not for his usual
- in reach      : enough time at his usual pace

The sample is one goalie, one practice and 73 reps, so the percentiles move
when the reps change. Reps are resampled (bootstrap) to give each pass the
chance it lands in each group, and 90% intervals on the counts. The margin is
also checked as a predictor of being set, with each rep scored by clock
inputs measured without it, against pass width alone.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .load import REPO_ROOT

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
FIGURES = REPO_ROOT / "reports" / "figures"
APP_DATA = REPO_ROOT / "app" / "data"
FPS = 60
SET_FPS = 3.0           # set rule: hips under 3 ft/s
MIN_MOVE_FT = 3.0       # his usual pace is taken from reps that needed at least this much travel
BEST_Q, USUAL_Q = 0.90, 0.50
N_BOOT = 2000
GROUPS = ["out of reach", "only at his best", "in reach"]
rng = np.random.default_rng(2027)


# ---------------------------------------------------------------- physics
def move_time(d: float, acc: float, stop: float, vmax: float) -> float:
    """Time to cover d ft from a standstill and slow back under SET_FPS.

    Speed up at acc, cap at vmax, slow down at stop (all ft, s). The clock
    stops when speed falls under SET_FPS, as the set rule does.
    """
    if d <= 0:
        return 0.0
    ramp = vmax ** 2 / (2 * acc) + vmax ** 2 / (2 * stop)
    if d >= ramp:
        peak = vmax
        t_up = vmax / acc + (d - ramp) / vmax
    else:
        peak = np.sqrt(2 * d * acc * stop / (acc + stop))
        t_up = peak / acc
    return float(t_up + max(peak - SET_FPS, 0.0) / stop)


# ---------------------------------------------------------------- measuring him
def push_measures(tracks: dict, report: pd.DataFrame) -> pd.DataFrame:
    """Per rep, from the pass to the release: top hip speed, hardest push
    before it, hardest stop after it (ft/s, ft/s^2)."""
    rows = []
    for s in report.itertuples(index=False):
        tr = tracks[s.shot_id].dropna(subset=["t", "hip_speed"])
        tr = tr[tr.t <= s.release_t]
        sp = tr.hip_speed.to_numpy()
        if len(sp) < 5:
            continue
        a = np.gradient(sp, 1 / FPS)
        k = int(sp.argmax())
        rows.append({"shot_id": s.shot_id, "top_speed_fps": float(sp[k]),
                     "push_acc_fps2": float(a[:k + 1].max()) if k > 0 else np.nan,
                     "stop_fps2": float(-a[k:].min()) if k < len(a) - 1 else np.nan})
    return pd.DataFrame(rows)


def clock_inputs(r: pd.DataFrame, q: float) -> dict:
    """Read time and push numbers at quantile q (for the read, 1 - q: a
    faster read is a smaller number). Speed and push come from reps that
    needed a real move; the stop only from reps where he did stop (set)."""
    moved = r[r.distance_to_spot_ft >= MIN_MOVE_FT]
    stopped = r[r.set_at_release]
    reads = r.read_s[r.read_s > 0]
    return {"read_s": float(np.quantile(reads, 1 - q)),
            "acc": float(np.nanquantile(moved.push_acc_fps2, q)),
            "stop": float(np.nanquantile(stopped.stop_fps2, q)),
            "vmax": float(np.quantile(moved.top_speed_fps, q))}


def clock(dist: np.ndarray, p: dict) -> np.ndarray:
    return np.array([p["read_s"] + move_time(x, p["acc"], p["stop"], p["vmax"]) for x in dist])


def classify(deadline: np.ndarray, best: np.ndarray, usual: np.ndarray) -> np.ndarray:
    return np.where(deadline < best, GROUPS[0], np.where(deadline < usual, GROUPS[1], GROUPS[2]))


def auc(y: np.ndarray, score: np.ndarray) -> float:
    """Chance a made rep scores higher than a missed one (ties count half)."""
    pos, neg = score[y], score[~y]
    return float(((pos[:, None] > neg[None, :]).sum() + 0.5 * (pos[:, None] == neg[None, :]).sum())
                 / (len(pos) * len(neg)))


# ---------------------------------------------------------------- build
def load_inputs() -> pd.DataFrame:
    from .load import load_all
    from .quality import clean_mask
    from .tracks import goalie_tracks

    d = pd.read_csv(DERIVED / "shot_report.csv")
    tb = pd.read_csv(DERIVED / "time_budget.csv")[["shot_id", "read_s", "move_s", "distance_to_spot_ft"]]
    _, frames, joints = load_all()
    tracks = goalie_tracks(joints, clean_mask(joints), frames)
    pm = push_measures(tracks, d)
    keep = ["shot_id", "shot_seq", "goalie_side", "pass_t_s", "pass_time_s", "release_t", "pass_lateral_ft",
            "wide_pass", "set_at_release", "not_set_reason", "btp_margin_s", "gap_in2"]
    r = d[keep].merge(tb, on="shot_id").merge(pm, on="shot_id", how="left")
    r["puck_clock_s"] = r.release_t - r.pass_t_s
    r["catch_clock_s"] = r.pass_time_s
    return r.sort_values("shot_seq").reset_index(drop=True)


def build(r: pd.DataFrame) -> tuple[pd.DataFrame, dict, dict]:
    best_p, usual_p = clock_inputs(r, BEST_Q), clock_inputs(r, USUAL_Q)
    dist = r.distance_to_spot_ft.to_numpy()
    r["best_clock_s"] = clock(dist, best_p)
    r["usual_clock_s"] = clock(dist, usual_p)
    r["margin_best_s"] = r.puck_clock_s - r.best_clock_s
    r["margin_usual_s"] = r.puck_clock_s - r.usual_clock_s
    r["reach"] = classify(r.puck_clock_s.to_numpy(), r.best_clock_s.to_numpy(), r.usual_clock_s.to_numpy())
    r["beat_catch_at_best"] = r.catch_clock_s >= r.best_clock_s

    # Bootstrap: resample reps, remeasure his clock, reclassify every pass.
    n = len(r)
    hits = np.zeros((n, len(GROUPS)))
    counts = []
    for _ in range(N_BOOT):
        b = r.iloc[rng.integers(0, n, n)]
        cb, cu = clock(dist, clock_inputs(b, BEST_Q)), clock(dist, clock_inputs(b, USUAL_Q))
        g = classify(r.puck_clock_s.to_numpy(), cb, cu)
        late = ~r.set_at_release.to_numpy()
        row = {}
        for k, name in enumerate(GROUPS):
            hits[:, k] += g == name
            row[name] = int((g == name).sum())
            row[f"late {name}"] = int(((g == name) & late).sum())
        counts.append(row)
    for k, name in enumerate(GROUPS):
        r[f"p_{name.replace(' ', '_')}"] = hits[:, k] / N_BOOT
    counts = pd.DataFrame(counts)

    # Leave-one-out margin: his clock measured without the rep it scores.
    loo = np.empty(n)
    for i in range(n):
        rest = r.drop(index=i)
        loo[i] = r.puck_clock_s[i] - clock(dist[i:i + 1], clock_inputs(rest, USUAL_Q))[0]
    r["margin_usual_loo_s"] = loo
    return r, {"best": best_p, "usual": usual_p}, counts


def summary(r: pd.DataFrame, params: dict, counts: pd.DataFrame) -> pd.DataFrame:
    rows = []

    def add(measure, value, lo=np.nan, hi=np.nan, n=np.nan, note=""):
        rows.append({"measure": measure, "value": value, "ci_low": lo, "ci_high": hi, "n": n, "note": note})

    for k, p in params.items():
        add(f"{k} read (s)", p["read_s"])
        add(f"{k} push (ft/s2)", p["acc"])
        add(f"{k} stop (ft/s2)", p["stop"])
        add(f"{k} top hip speed (ft/s)", p["vmax"])
    late = ~r.set_at_release
    for g in GROUPS:
        m = r.reach == g
        lo, hi = np.quantile(counts[g], [0.05, 0.95])
        add(f"passes {g}", int(m.sum()), lo, hi, len(r))
        lo, hi = np.quantile(counts[f"late {g}"], [0.05, 0.95])
        add(f"late reps {g}", int((m & late).sum()), lo, hi, int(late.sum()))
        if m.any():
            add(f"set rate, {g}", r.set_at_release[m].mean(), n=int(m.sum()))
            add(f"net given away, {g} (in2)", r.gap_in2[m].mean(), n=int(m.sum()))
    add("puck clock, median (s)", r.puck_clock_s.median(), n=len(r))
    add("usual clock, median (s)", r.usual_clock_s.median(), n=len(r))
    add("best clock, median (s)", r.best_clock_s.median(), n=len(r))
    add("catch beaten at his best (share)", r.beat_catch_at_best.mean(), n=len(r),
        note="could he be set before the shooter even had the puck")
    add("catch beaten at his usual pace (share)", (r.catch_clock_s >= r.usual_clock_s).mean(), n=len(r))
    wide = r.pass_lateral_ft >= 15
    add("spare time at his usual pace, passes 15 ft or more (s, median)", r.margin_usual_s[wide].median(), n=int(wide.sum()))
    add("spare time at his usual pace, shorter passes (s, median)", r.margin_usual_s[~wide].median(), n=int((~wide).sum()))
    add("puck clock, passes 15 ft or more (s, median)", r.puck_clock_s[wide].median(), n=int(wide.sum()))
    add("puck clock, shorter passes (s, median)", r.puck_clock_s[~wide].median(), n=int((~wide).sum()))
    for why in ("still moving", "off angle"):
        m = r.not_set_reason == why
        add(f"spare time at his usual pace, late reps {why} (s, median)", r.margin_usual_s[m].median(), n=int(m.sum()))
    s = r[r.set_at_release]
    actual = s.read_s + s.move_s
    calib = float((actual - s.usual_clock_s).median())
    add("set reps: actual read+move minus usual clock, median (s)", calib,
        n=len(s), note="calibration: near zero means the usual clock matches what he does when he makes it")
    for why in ("still moving", "off angle"):
        m = r.not_set_reason == why
        add(f"late reps {why} in reach with the usual clock slowed to match his set reps",
            int((r.margin_usual_s[m] >= calib).sum()), n=int(m.sum()), note=f"usual clock + {calib:.2f} s")
    y = r.set_at_release.to_numpy()
    add("AUC, margin at his usual pace (held out)", auc(y, r.margin_usual_loo_s.to_numpy()), n=len(r))
    add("AUC, pass width alone", auc(y, -r.pass_lateral_ft.to_numpy()), n=len(r))
    add("AUC, puck clock alone", auc(y, r.puck_clock_s.to_numpy()), n=len(r))
    out = pd.DataFrame(rows)
    for c in ("value", "ci_low", "ci_high"):
        out[c] = out[c].astype(float).round(4)
    return out


# ---------------------------------------------------------------- outputs
def app_json(r: pd.DataFrame, params: dict, summ: pd.DataFrame, path=None) -> None:
    def val(m):
        row = summ[summ.measure == m].iloc[0]
        return [None if pd.isna(row[c]) else round(float(row[c]), 3) for c in ("value", "ci_low", "ci_high")]

    out = {
        "n": len(r),
        "params": {k: {kk: round(vv, 3) for kk, vv in p.items()} for k, p in params.items()},
        "groups": GROUPS,
        "counts": {g: val(f"passes {g}") for g in GROUPS},
        "late": {g: val(f"late reps {g}") for g in GROUPS},
        "n_late": int((~r.set_at_release).sum()),
        "auc": {"margin": val("AUC, margin at his usual pace (held out)")[0],
                "width": val("AUC, pass width alone")[0]},
        "calibration_s": val("set reps: actual read+move minus usual clock, median (s)")[0],
        "catch_at_best": val("catch beaten at his best (share)")[0],
        "spare": {"wide": val("spare time at his usual pace, passes 15 ft or more (s, median)")[0],
                  "short": val("spare time at his usual pace, shorter passes (s, median)")[0],
                  "still moving": val("spare time at his usual pace, late reps still moving (s, median)")[0],
                  "off angle": val("spare time at his usual pace, late reps off angle (s, median)")[0]},
        "late_reason": {why: int((r.not_set_reason == why).sum()) for why in ("still moving", "off angle")},
        "slowed_in_reach": {why: val(f"late reps {why} in reach with the usual clock slowed to match his set reps")[0]
                            for why in ("still moving", "off angle")},
        # [id, puck clock, best clock, usual clock, set 0/1, group index, chance in reach,
        #  chance out of reach, distance ft, pass width ft, late reason ('' when set)]
        "shots": [[s.shot_id, round(s.puck_clock_s, 3), round(s.best_clock_s, 3), round(s.usual_clock_s, 3),
                   int(s.set_at_release), GROUPS.index(s.reach), round(s.p_in_reach, 2), round(s.p_out_of_reach, 2),
                   round(s.distance_to_spot_ft, 2), round(s.pass_lateral_ft, 1),
                   "" if s.set_at_release else s.not_set_reason] for s in r.itertuples()],
    }
    path = path or APP_DATA / "in_time.json"
    path.write_text(json.dumps(out, separators=(",", ":")))


def figure(r: pd.DataFrame, calib: float, path=None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = [("Set at the release", r.set_at_release, "#1f5f8b"),
            ("Late: still moving", r.not_set_reason == "still moving", "#c0392b"),
            ("Late: stopped off the line", r.not_set_reason == "off angle", "#d68910")]
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    jit = np.random.default_rng(1)
    for i, (lab, m, col) in enumerate(rows):
        y = i + jit.uniform(-0.22, 0.22, int(m.sum()))
        ax.hlines(y, r.margin_usual_s[m], r.margin_best_s[m], color="#cfcfcf", lw=1, zorder=1)
        ax.scatter(r.margin_usual_s[m], y, s=22, color=col, zorder=2)
        ax.text(-1.05, i, f"{lab} ({int(m.sum())})", ha="left", va="center", fontsize=9)
    ax.axvline(0, color="#333", lw=1)
    ax.axvline(calib, color="#333", lw=1, ls=":")
    ax.text(0.02, 2.55, "no time to spare", fontsize=8, va="bottom")
    ax.text(calib + 0.02, -0.55, f"+{calib:.2f} s: his usual clock slowed\nto match the reps he made", fontsize=7.5, va="top")
    ax.set_yticks([])
    ax.set_ylim(2.7, -0.95)
    ax.set_xlim(-1.08, max(r.margin_best_s.max(), 2.0) + 0.1)
    ax.set_xlabel("Spare time at the release at his usual pace (s); grey line out to his best")
    ax.set_title("Can he get there in time? Every pass was in reach for his best push", fontsize=10.5, loc="left")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(path or FIGURES / "in_time.png")
    plt.close(fig)


def main() -> None:
    r = load_inputs()
    r, params, counts = build(r)
    summ = summary(r, params, counts)
    cols = ["shot_id", "shot_seq", "goalie_side", "pass_lateral_ft", "distance_to_spot_ft", "puck_clock_s",
            "catch_clock_s", "best_clock_s", "usual_clock_s", "margin_best_s", "margin_usual_s",
            "margin_usual_loo_s", "reach", "p_out_of_reach", "p_only_at_his_best", "p_in_reach",
            "beat_catch_at_best", "set_at_release", "not_set_reason", "read_s", "move_s",
            "top_speed_fps", "push_acc_fps2", "stop_fps2", "gap_in2"]
    r[cols].round(4).to_csv(DERIVED / "in_time.csv", index=False)
    summ.to_csv(METHODS / "in_time.csv", index=False)
    app_json(r, params, summ)
    figure(r, float(summ.loc[summ.measure.str.startswith('set reps: actual'), 'value'].iloc[0]))
    pd.set_option("display.width", 200)
    print(summ.to_string(index=False))
    print(pd.crosstab(r.reach, r.set_at_release.map({True: "set", False: "late"})))


if __name__ == "__main__":
    main()
