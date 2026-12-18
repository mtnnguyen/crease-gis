"""Time budget: where the time goes between the pass and being set.

Usage:  python -m creasegis.time_budget      (after coach_report)
Writes data/derived/time_budget.csv (one row per rep) and
reports/methods/time_budget_tests.csv.

Each clip starts at the pass. For every rep:
- read     : pass to the first moment his hips move faster than 3 ft/s
             (zero if he was already moving)
- move     : that moment to the moment he is set (or, if the pass beat him,
             to when he got set after the release, capped at the puck's arrival)
- best     : his own best possible time to cover the straight-line distance
             from where he started to the ideal spot (the ghost's hips): start
             from rest, accelerate at his peak rate, cap at his top speed. Both
             come from his capability curves (reachability.py).
- push efficiency = best / move, so 1.0 means he got there as fast as his
             best push allows ("movement efficiency relative to a feasible
             interception", in the organisers' words).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .events import detect_all
from .load import REPO_ROOT, load_all
from .positioning import FIXES, J, place, release_inputs
from .quality import clean_mask
from .tracks import goalie_tracks

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
MOVE_FPS = 3.0          # same threshold as the set rule
MIN_FRAMES = 3          # hips must stay above it for 3 frames (0.05 s)
rng = np.random.default_rng(207)


def best_time(d: float, acc: float, vmax: float) -> float:
    """Shortest time to cover d ft from rest with acceleration acc, capped at vmax."""
    d_acc = vmax ** 2 / (2 * acc)
    if d <= d_acc:
        return float(np.sqrt(2 * d / acc))
    return vmax / acc + (d - d_acc) / vmax


def onset_time(tr: pd.DataFrame) -> float:
    """First time hip speed stays above MOVE_FPS for MIN_FRAMES frames."""
    fast = (tr.hip_speed > MOVE_FPS).to_numpy()
    run = np.convolve(fast.astype(int), np.ones(MIN_FRAMES, int), "valid") == MIN_FRAMES
    idx = np.flatnonzero(run)
    return float(tr.t.iloc[idx[0]]) if len(idx) else np.nan


def perm_p(a, b, n=10000) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    pooled, obs = np.concatenate([a, b]), abs(np.mean(a) - np.mean(b))
    hits = sum(abs((s := rng.permutation(pooled))[:len(a)].mean() - s[len(a):].mean()) >= obs for _ in range(n))
    return (hits + 1) / (n + 1)


def build() -> pd.DataFrame:
    d = pd.read_csv(DERIVED / "shot_report.csv").set_index("shot_id")
    cap = pd.read_csv(DERIVED / "capability_curves.csv")
    body = cap[cap.group == "body"].iloc[0]
    acc, vmax = float(body.max_acc_fps2), float(body.vmax_fps)

    shots, frames, joints = load_all()
    events = detect_all(frames)
    tracks = goalie_tracks(joints, clean_mask(joints), frames)
    inp = release_inputs(joints, frames, events, tracks)

    rows = []
    for r in inp.itertuples(index=False):
        s = d.loc[r.shot_id]
        tr = tracks[r.shot_id].dropna(subset=["t", "hip_speed"])
        t0 = float(tr.t.iloc[0])
        set_abs = min(s.release_t - s.btp_margin_s, s.release_t + s.arrival_time_s)
        onset = onset_time(tr[tr.t <= set_abs])
        onset = t0 if np.isnan(onset) else max(onset, t0)
        hip0 = tr[["MID_HIP_x", "MID_HIP_y"]].iloc[0].to_numpy()
        ghost = place(r.pose, r.puck_xy, r.facing, FIXES, s.ideal_depth_ft)[J["MID_HIP"], :2]
        dist = float(np.linalg.norm(ghost - hip0))
        move = set_abs - onset
        best = best_time(dist, acc, vmax)
        rows.append({
            "shot_id": r.shot_id, "goalie_side": s.goalie_side, "wide_pass": bool(s.wide_pass),
            "set_at_release": bool(s.set_at_release), "not_set_reason": s.not_set_reason,
            "n_pushes": s.n_pushes, "distance_to_spot_ft": dist,
            "read_s": onset - t0, "move_s": move, "best_s": best,
            "push_efficiency": min(best / move, 1.0) if move > 0 else np.nan,
            "time_lost_s": move - best,
        })
    return pd.DataFrame(rows)


def tests(tb: pd.DataFrame) -> pd.DataFrame:
    out = []
    groups = {"long vs shorter passes": tb.wide_pass, "late vs set": ~tb.set_at_release}
    for label, g in groups.items():
        for col in ("read_s", "move_s", "best_s", "time_lost_s", "push_efficiency", "distance_to_spot_ft"):
            a, b = tb.loc[g, col].dropna(), tb.loc[~g, col].dropna()
            out.append({"comparison": label, "measure": col, "n_group": len(a), "n_rest": len(b),
                        "mean_group": a.mean(), "mean_rest": b.mean(), "diff": a.mean() - b.mean(),
                        "p": perm_p(a, b)})
    one = tb.n_pushes <= 1
    for col in ("push_efficiency", "time_lost_s"):
        a, b = tb.loc[~one, col].dropna(), tb.loc[one, col].dropna()
        out.append({"comparison": "two or more pushes vs one", "measure": col, "n_group": len(a), "n_rest": len(b),
                    "mean_group": a.mean(), "mean_rest": b.mean(), "diff": a.mean() - b.mean(), "p": perm_p(a, b)})
    return pd.DataFrame(out)


def main() -> None:
    tb = build()
    tb.round(4).to_csv(DERIVED / "time_budget.csv", index=False)
    t = tests(tb)
    t.round(4).to_csv(METHODS / "time_budget_tests.csv", index=False)
    pd.set_option("display.width", 200)
    print(tb[["read_s", "move_s", "best_s", "push_efficiency", "time_lost_s", "distance_to_spot_ft"]].describe().round(3))
    print(t.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
