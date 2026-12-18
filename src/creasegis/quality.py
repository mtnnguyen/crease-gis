"""Tracking quality audit: find glitch frames before we trust any movement metric.

Idea
----
Bones do not change length. The distance from knee to ankle (shin) should be
the same in every frame, so when the tracked shin suddenly measures 5 ft, one
of those two keypoints is wrong in that frame. We use that to flag glitches.

Rules (per frame)
-----------------
1. Segment outlier: a segment is flagged when its length is more than
   ``MAD_K`` robust MADs (MAD * 1.4826) from that segment's session median.
2. Blame: a joint is flagged when *every* segment it belongs to is flagged
   (a bad knee breaks both thigh and shin; a bad ankle only breaks the shin).
   If a flagged segment has no blamed endpoint we flag both ends, to be safe.
3. Speed spike: a joint is also flagged when it moves faster than
   ``MAX_JOINT_SPEED`` ft/s between frames (no goalie body part does that).
4. MID_HIP is the average of the two hips in this data, so it is ok only when
   both hips are ok.

Drift: if tracking slowly "stretches" the skeleton over the session, every
movement metric would drift with it. We test per-shot median segment lengths
against shot_seq (controlling for shooter side) and keep a per-shot
``scale_index`` as a covariate for the fatigue models.

Run: ``PYTHONPATH=src python -m creasegis.quality``
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from .load import JOINTS, REPO_ROOT, load_all

DERIVED = REPO_ROOT / "data" / "derived"
FIGURES = REPO_ROOT / "reports" / "figures"

MAD_K = 3.0
MAX_JOINT_SPEED = 40.0  # ft/s
FPS = 60.0

SEGMENTS = {
    "left_thigh": ("LEFT_HIP", "LEFT_KNEE"),
    "right_thigh": ("RIGHT_HIP", "RIGHT_KNEE"),
    "left_shin": ("LEFT_KNEE", "LEFT_ANKLE"),
    "right_shin": ("RIGHT_KNEE", "RIGHT_ANKLE"),
    "left_upper_arm": ("LEFT_SHOULDER", "LEFT_ELBOW"),
    "right_upper_arm": ("RIGHT_SHOULDER", "RIGHT_ELBOW"),
    "left_forearm": ("LEFT_ELBOW", "LEFT_WRIST"),
    "right_forearm": ("RIGHT_ELBOW", "RIGHT_WRIST"),
    "pelvis": ("LEFT_HIP", "RIGHT_HIP"),
    "shoulders": ("LEFT_SHOULDER", "RIGHT_SHOULDER"),
}


def wide_joints(joints: pd.DataFrame) -> pd.DataFrame:
    """Pivot joints to one row per (shot_id, frame) with columns like LEFT_HIP_x."""
    w = joints.pivot_table(index=["shot_id", "frame"], columns="joint", values=["x", "y", "z"])
    w.columns = [f"{j}_{c}" for c, j in w.columns]
    return w.sort_index()


def segment_lengths(w: pd.DataFrame) -> pd.DataFrame:
    """Length (ft) of every segment in SEGMENTS for each frame."""
    out = {}
    for name, (a, b) in SEGMENTS.items():
        out[name] = np.sqrt(sum((w[f"{a}_{c}"] - w[f"{b}_{c}"]) ** 2 for c in "xyz"))
    return pd.DataFrame(out, index=w.index)


def robust_z(s: pd.Series) -> pd.Series:
    """(value - median) / (1.4826 * MAD)."""
    med = s.median()
    mad = 1.4826 * (s - med).abs().median()
    return (s - med) / mad


def segment_flags(seg: pd.DataFrame) -> pd.DataFrame:
    return seg.apply(robust_z).abs() > MAD_K


def joint_flags(w: pd.DataFrame, seg_bad: pd.DataFrame) -> pd.DataFrame:
    """Boolean (shot_id, frame) x joint table: True = glitch."""
    bad = pd.DataFrame(False, index=w.index, columns=JOINTS)
    member = {j: [s for s, ends in SEGMENTS.items() if j in ends] for j in JOINTS}
    # rule 2: blame joints whose segments are all broken
    for j, segs in member.items():
        if segs:
            bad[j] = seg_bad[segs].all(axis=1)
    # unexplained broken segments: flag both ends
    for s, (a, b) in SEGMENTS.items():
        orphan = seg_bad[s] & ~bad[a] & ~bad[b]
        bad[a] |= orphan
        bad[b] |= orphan
    # rule 3: speed spikes (frame-to-frame displacement)
    for j in JOINTS:
        d = w[[f"{j}_x", f"{j}_y", f"{j}_z"]].groupby(level="shot_id").diff()
        speed = np.sqrt((d ** 2).sum(axis=1, min_count=3)) * FPS
        bad[j] |= speed > MAX_JOINT_SPEED
    # rule 4: MID_HIP is derived from both hips
    bad["MID_HIP"] |= bad["LEFT_HIP"] | bad["RIGHT_HIP"]
    return bad


def clean_mask(joints: pd.DataFrame) -> pd.DataFrame:
    """Long table [shot_id, frame, joint, ok] that other modules join on."""
    w = wide_joints(joints)
    bad = joint_flags(w, segment_flags(segment_lengths(w)))
    long = (~bad).stack().rename("ok").reset_index()
    long.columns = ["shot_id", "frame", "joint", "ok"]
    return long


def audit(joints: pd.DataFrame, shots: pd.DataFrame) -> dict:
    """Run the full audit. Returns a dict of tables."""
    w = wide_joints(joints)
    seg = segment_lengths(w)
    seg_bad = segment_flags(seg)
    bad = joint_flags(w, seg_bad)

    by_joint = bad.mean().sort_values(ascending=False).rename("glitch_rate").to_frame()
    by_segment = pd.DataFrame({
        "median_ft": seg.median(),
        "robust_sd_ft": 1.4826 * (seg - seg.median()).abs().median(),
        "raw_sd_ft": seg.std(),
        "flag_rate": seg_bad.mean(),
    })

    # per-shot quality + scale drift (median segment length / session median)
    clean_seg = seg.where(~seg_bad)
    ratio = clean_seg / seg.median()
    per_shot = pd.DataFrame({
        "glitch_rate": bad.mean(axis=1).groupby(level="shot_id").mean(),
        "lower_body_glitch_rate": bad[[j for j in JOINTS if "KNEE" in j or "ANKLE" in j or "HIP" in j]]
        .mean(axis=1).groupby(level="shot_id").mean(),
        "frames_any_glitch": bad.any(axis=1).groupby(level="shot_id").mean(),
        "scale_index": ratio.median(axis=1).groupby(level="shot_id").median(),
    })
    for s in ["left_shin", "right_shin", "left_thigh", "right_thigh", "pelvis", "shoulders"]:
        per_shot[f"{s}_median_ft"] = clean_seg[s].groupby(level="shot_id").median()
    per_shot = per_shot.reset_index().merge(shots[["shot_id", "shot_seq"]], on="shot_id")
    per_shot = per_shot.sort_values("shot_seq").reset_index(drop=True)
    # shooter side by block: shots 1-41 from the right, 42+ from the left
    per_shot["side_block"] = np.where(per_shot.shot_seq <= 41, "right", "left")

    # drift tests: segment length ~ shot_seq + side, HC3 standard errors
    drift_rows = []
    for col in ["scale_index", "glitch_rate"] + [c for c in per_shot if c.endswith("_median_ft")]:
        fit = smf.ols(f"{col} ~ shot_seq + C(side_block)", data=per_shot).fit(cov_type="HC3")
        b, (lo, hi) = fit.params["shot_seq"], fit.conf_int().loc["shot_seq"]
        drift_rows.append({"measure": col, "slope_per_10_shots": 10 * b,
                           "ci_low": 10 * lo, "ci_high": 10 * hi, "p": fit.pvalues["shot_seq"],
                           "session_mean": per_shot[col].mean()})
    drift = pd.DataFrame(drift_rows)
    return {"by_joint": by_joint, "by_segment": by_segment, "per_shot": per_shot, "drift": drift}


def plot_glitch_by_joint(by_joint: pd.DataFrame, path) -> None:
    import matplotlib.pyplot as plt

    d = by_joint.sort_values("glitch_rate")
    fig, ax = plt.subplots(figsize=(6, 5))
    colors = ["#c0392b" if r > 0.02 else "#7f8c8d" for r in d.glitch_rate]
    ax.barh(d.index, 100 * d.glitch_rate, color=colors)
    ax.set_xlabel("% of frames flagged as tracking glitch")
    ax.set_title("Tracking glitch rate by joint (red: > 2%)")
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    shots, _, joints = load_all()
    res = audit(joints, shots)
    DERIVED.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    res["per_shot"].to_csv(DERIVED / "quality_by_shot.csv", index=False)
    res["by_joint"].to_csv(DERIVED / "quality_by_joint.csv")
    res["drift"].to_csv(DERIVED / "quality_drift.csv", index=False)
    plot_glitch_by_joint(res["by_joint"], FIGURES / "glitch_rate_by_joint.png")
    pd.set_option("display.width", 200)
    print(res["by_segment"].round(3))
    print(res["by_joint"].round(4).T)
    print(res["drift"].round(4))


if __name__ == "__main__":
    main()
