"""Checks a goalie coach asked about after reading the findings.

Usage:  python -m creasegis.coach_checks      (after coach_report)
Writes reports/methods/coach_checks.csv.

- push vs stop : do his harder pushes carry him further past the angle line?
                 Reps are split into thirds by peak hip speed between the pass
                 and the release, and the over-slide (hips past the puck line
                 toward the far post, in inches) is compared across them.
- short side   : on the reps where he stopped more than 1 degree past the
                 line, how much net opened on the short side (the shooter's
                 side of the net) and how much he closed on the far side.
- patience     : was he already down at the release? Down means both knee
                 joints within 0.5 ft of the ice (a butterfly). Also the time
                 from the release until he is down.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .load import REPO_ROOT, load_all

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
KNEE_DOWN_FT = 0.5
BLOCKER_IN2 = 8 * 15      # blocker face, 8 x 15 in, the size used in the replay
rng = np.random.default_rng(207)


def boot_ci(x: np.ndarray, n: int = 2000) -> tuple[float, float]:
    means = [rng.choice(x, len(x)).mean() for _ in range(n)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def knee_heights(d: pd.DataFrame) -> pd.DataFrame:
    """Higher of the two knee joints, per frame, for every rep in shot_report."""
    _, frames, joints = load_all()
    k = joints[joints.joint.isin(["LEFT_KNEE", "RIGHT_KNEE"])]
    k = k.groupby(["shot_id", "frame"]).z.max().rename("knee_z").reset_index()
    k = k.merge(frames[["shot_id", "frame", "t"]], on=["shot_id", "frame"])
    return k.merge(d[["shot_id", "release_frame", "release_t"]], on="shot_id")


def patience(d: pd.DataFrame) -> dict:
    k = knee_heights(d)
    at_rel, drop = [], []
    for _, g in k.groupby("shot_id"):
        g = g.sort_values("frame")
        rf = g.release_frame.iloc[0]
        # median over the release frame and one either side, to ride out a glitch frame
        at_rel.append(g.knee_z[(g.frame >= rf - 1) & (g.frame <= rf + 1)].median())
        down = g[(g.knee_z < KNEE_DOWN_FT) & (g.frame >= rf)]
        drop.append(down.t.iloc[0] - g.release_t.iloc[0] if len(down) else np.nan)
    at_rel, drop = np.array(at_rel), np.array(drop)
    return {
        "down_at_release": int((at_rel < KNEE_DOWN_FT).sum()),
        "down_at_release_0.4ft": int((at_rel < 0.4).sum()),
        "down_at_release_0.6ft": int((at_rel < 0.6).sum()),
        "knee_height_release_ft": float(np.median(at_rel)),
        "drop_after_release_s": float(np.nanmedian(drop)),
        "never_down": int(np.isnan(drop).sum()),
    }


def main() -> None:
    d = pd.read_csv(DERIVED / "shot_report.csv")
    rows = []

    def add(check, measure, value, lo=np.nan, hi=np.nan, n=np.nan):
        rows.append({"check": check, "measure": measure, "value": value, "ci_lo": lo, "ci_hi": hi, "n": n})

    past = (-d.angle_offset_short_ft * 12).to_numpy()
    third = pd.qcut(d.peak_hip_speed_fps, 3, labels=["softest", "middle", "hardest"])
    for name in third.cat.categories:
        x = past[(third == name).to_numpy()]
        add("push vs stop", f"inches past the line, {name} third of pushes", x.mean(), *boot_ci(x), len(x))
    hard = past[(third != "softest").to_numpy()]
    soft = past[(third == "softest").to_numpy()]
    diffs = [rng.choice(hard, len(hard)).mean() - rng.choice(soft, len(soft)).mean() for _ in range(2000)]
    add("push vs stop", "inches past the line, top two thirds minus softest third",
        hard.mean() - soft.mean(), np.percentile(diffs, 2.5), np.percentile(diffs, 97.5), len(d))
    add("push vs stop", "Spearman, peak hip speed vs inches past the line",
        d.peak_hip_speed_fps.rank().corr(pd.Series(past).rank()), n=len(d))

    over = ((d.angle_off_deg > 1) & (past > 0)).to_numpy()
    short = (d.gap_near_low_in2 + d.gap_near_high_in2).to_numpy()
    far = (d.gap_far_low_in2 + d.gap_far_high_in2).to_numpy()
    add("short side", "short-side net opened (in²), reps >1 degree past the line", short[over].mean(),
        *boot_ci(short[over]), int(over.sum()))
    add("short side", "far-side net closed (in², negative = covered), same reps", far[over].mean(),
        *boot_ci(far[over]), int(over.sum()))
    add("short side", "net given away (in²), same reps", d.gap_in2[over].mean(), *boot_ci(d.gap_in2[over].to_numpy()),
        int(over.sum()))
    add("short side", "blocker faces (8 x 15 in) of short side opened, same reps", short[over].mean() / BLOCKER_IN2,
        n=int(over.sum()))

    for k, v in patience(d).items():
        add("patience", k, v, n=len(d))

    out = pd.DataFrame(rows)
    out.to_csv(METHODS / "coach_checks.csv", index=False, float_format="%.3f")
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
