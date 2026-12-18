"""Set-at-Release Readiness: was the goalie set, square and centred when the puck left the stick?

Components (all measured on cleaned, smoothed tracks, see tracks.py)
-------------------------------------------------------------------
stillness_fps   mean MID_HIP planar speed over the 0.15 s before release (lower = more set)
set_time_s      time between the last moment hip speed was >= SET_SPEED and release
                (how long he had been set; 0 = still moving at release)
squareness_deg  angle between his facing direction (horizontal normal to the shoulder
                line) and the line from his hips to the puck (0 = chest square to the
                shooter). The hip-line version is kept as square_hips_deg, but it
                barely agrees with the shoulder version (see reliability), so the
                shoulder line, which is also how coaches judge "square", is primary.
depth_ft        distance of MID_HIP in front of the goal line
centering_ft    perpendicular offset of MID_HIP from the puck-to-net-centre line.
                Signed: + = cheated to the short side (shooter's side), - = far side
ankle_rel, hip_rel   ankle width and hip height relative to his session medians
                (0 = his usual stance, +0.10 = 10 % wider / taller)

Readiness score (0-100)
-----------------------
Each component is turned into "higher = more ready", robust-z scored against
this goalie's own session (median / 1.4826*MAD), clipped to +-3, and averaged
with equal weights:
  + stillness      : -stillness_fps
  + set time       : +min(set_time_s, SET_CAP)      (beyond SET_CAP extra time adds nothing)
  + squareness     : -squareness_deg
  + centering      : -|centering_ft|
  + depth control  : -|depth_ft - median depth for that shooter side|
  + stance control : -(|ankle_rel| + |hip_rel|) / 2  (deviation from his normal stance)
The composite is mapped through the normal CDF:  score = 100 * Phi(composite / sd).
So 50 = his median shot, 84 = one SD more ready than his norm.
The score is *relative to this goalie*; it is not a cross-goalie rating.

Run: ``PYTHONPATH=src python -m creasegis.readiness``
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .events import detect_all
from .load import GOAL_LINE_X, REPO_ROOT, load_all
from .quality import DERIVED, FIGURES, clean_mask
from .tracks import goalie_tracks

PRE_FRAMES = 9          # 0.15 s at 60 fps
SET_SPEED = 3.0         # ft/s, ~90th percentile of hip speed just before release
SET_CAP = 1.0           # s
N_BOOT = 2000
RNG = np.random.default_rng(207)

COMPONENTS = ["stillness_fps", "set_time_s", "squareness_deg", "depth_ft",
              "centering_ft", "ankle_rel", "hip_rel"]


def facing_vector(row: pd.Series, part: str) -> np.ndarray:
    """Horizontal unit normal to the left->right line of ``part`` (HIP or SHOULDER).

    With +z up, facing = z_hat x (right - left); in this data it points toward
    -x (out of the net), as expected.
    """
    dx = row[f"RIGHT_{part}_x"] - row[f"LEFT_{part}_x"]
    dy = row[f"RIGHT_{part}_y"] - row[f"LEFT_{part}_y"]
    v = np.array([-dy, dx])
    return v / np.linalg.norm(v)


def angle_between(a: np.ndarray, b: np.ndarray) -> float:
    cos = np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.degrees(np.arccos(np.clip(cos, -1, 1))))


def set_time(track: pd.DataFrame, release_frame: int, threshold: float = SET_SPEED) -> float:
    """Seconds since hip speed was last >= threshold (searching back from release)."""
    pre = track.loc[:release_frame]
    moving = pre.index[pre.hip_speed >= threshold]
    if len(moving) == 0:
        return float(pre.t.iloc[-1] - pre.t.iloc[0])
    return float(track.t[release_frame] - track.t[moving[-1]])


def window_components(win: pd.DataFrame, puck_xy: np.ndarray) -> dict:
    """Components that are averages over a window of frames (ends at release)."""
    m = win.mean()
    hip = np.array([m.MID_HIP_x, m.MID_HIP_y])
    to_puck = puck_xy - hip
    face_h = np.mean([facing_vector(r, "HIP") for _, r in win.iterrows()], axis=0)
    face_s = np.mean([facing_vector(r, "SHOULDER") for _, r in win.iterrows()], axis=0)
    # perpendicular offset from the puck -> net-centre line
    net = np.array([GOAL_LINE_X, 0.0])
    d = (net - puck_xy) / np.linalg.norm(net - puck_xy)
    rel = hip - puck_xy
    perp = rel - np.dot(rel, d) * d
    short_side = np.sign(puck_xy[1]) if puck_xy[1] != 0 else 1.0
    ankle_w = np.hypot(m.LEFT_ANKLE_x - m.RIGHT_ANKLE_x, m.LEFT_ANKLE_y - m.RIGHT_ANKLE_y)
    return {
        "stillness_fps": float(win.hip_speed.mean()),
        "squareness_deg": angle_between(face_s, to_puck),
        "square_hips_deg": angle_between(face_h, to_puck),
        "square_shoulders_deg": angle_between(face_s, to_puck),
        "depth_ft": float(GOAL_LINE_X - m.MID_HIP_x),
        "centering_ft": float(np.sign(perp[1]) * short_side * np.linalg.norm(perp)),
        "ankle_w_ft": float(ankle_w),
        "hip_h_ft": float(m.MID_HIP_z),
    }


def measure(events: pd.DataFrame, tracks: dict, shots: pd.DataFrame) -> pd.DataFrame:
    """One row per detected shot: full-window components plus half-window copies
    (suffix _a = first half of the 0.15 s window, _b = second half) for reliability."""
    rows = []
    for _, e in events.iterrows():
        tr = tracks[e.shot_id]
        r = int(e.release_frame)
        puck = np.array([e.release_x, e.release_y])
        full = window_components(tr.loc[r - PRE_FRAMES:r], puck)
        half_a = window_components(tr.loc[r - PRE_FRAMES:r - 5], puck)
        half_b = window_components(tr.loc[r - 4:r], puck)
        # an earlier, non-overlapping window (0.3-0.45 s before release); its
        # smoothing kernel never touches the release window
        early = window_components(tr.loc[r - 27:r - 18], puck)
        row = {"shot_id": e.shot_id, **full}
        row.update({f"{k}_a": v for k, v in half_a.items()})
        row.update({f"{k}_b": v for k, v in half_b.items()})
        row.update({f"{k}_c": v for k, v in early.items()})
        row["set_time_s"] = set_time(tr, r)
        row["set_time_lo_s"] = set_time(tr, r, SET_SPEED - 0.5)
        row["set_time_hi_s"] = set_time(tr, r, SET_SPEED + 0.5)
        rows.append(row)
    d = pd.DataFrame(rows).merge(shots[["shot_id", "shot_seq"]], on="shot_id")
    d = d.merge(events[["shot_id", "release_x", "release_y", "speed_fps", "on_net"]], on="shot_id")
    d["shooter_side"] = np.where(d.release_y < 0, "right", "left")
    d["shot_distance_ft"] = np.hypot(GOAL_LINE_X - d.release_x, d.release_y)
    for suf in ["", "_a", "_b", "_c"]:
        d[f"ankle_rel{suf}"] = d[f"ankle_w_ft{suf}"] / d.ankle_w_ft.median() - 1
        d[f"hip_rel{suf}"] = d[f"hip_h_ft{suf}"] / d.hip_h_ft.median() - 1
    return d.sort_values("shot_seq").reset_index(drop=True)


def robust_z(s: pd.Series, ref: pd.Series | None = None) -> pd.Series:
    ref = s if ref is None else ref
    med = ref.median()
    mad = 1.4826 * (ref - med).abs().median()
    return ((s - med) / mad).clip(-3, 3)


def oriented(d: pd.DataFrame, suf: str = "") -> pd.DataFrame:
    """The six score inputs with sign flipped so that higher = more ready."""
    depth_med = d.groupby("shooter_side").depth_ft.transform("median")
    st = f"set_time_s{suf}" if f"set_time_s{suf}" in d else "set_time_s"
    return pd.DataFrame({
        "stillness": -d[f"stillness_fps{suf}"],
        "set_time": d[st].clip(upper=SET_CAP),
        "squareness": -d[f"squareness_deg{suf}"],
        "centering": -d[f"centering_ft{suf}"].abs(),
        "depth_control": -(d[f"depth_ft{suf}"] - depth_med).abs(),
        "stance_control": -(d[f"ankle_rel{suf}"].abs() + d[f"hip_rel{suf}"].abs()) / 2,
    })


def readiness_score(d: pd.DataFrame, suf: str = "") -> tuple[pd.Series, pd.DataFrame]:
    """Composite score (0-100). z-scores use the full-window distribution as the
    reference so half-window scores are on the same scale."""
    ref = oriented(d)
    z = oriented(d, suf).apply(lambda c: robust_z(c, ref[c.name]))
    comp = z.mean(axis=1)
    ref_comp = ref.apply(robust_z).mean(axis=1)
    centred = (comp - ref_comp.median()) / ref_comp.std()
    return pd.Series(100 * stats.norm.cdf(centred), index=d.index), z


# ---------------------------------------------------------------- reliability
def icc(a: np.ndarray, b: np.ndarray, kind: str = "ICC2") -> float:
    """ICC between two measurements (a, b) of the same n targets, from the
    two-way ANOVA mean squares (Shrout & Fleiss). ICC2 = two-way random,
    absolute agreement, single measure; ICC1 = one-way random.
    Matches pingouin.intraclass_corr; written out so bootstrapping is fast."""
    x = np.column_stack([a, b])
    n, k = x.shape
    grand = x.mean()
    msr = k * ((x.mean(axis=1) - grand) ** 2).sum() / (n - 1)          # between targets
    msc = n * ((x.mean(axis=0) - grand) ** 2).sum() / (k - 1)          # between raters
    sse = ((x - x.mean(axis=1, keepdims=True) - x.mean(axis=0) + grand) ** 2).sum()
    mse = sse / ((n - 1) * (k - 1))
    msw = (((x - x.mean(axis=1, keepdims=True)) ** 2).sum()) / (n * (k - 1))
    if kind == "ICC1":
        return float((msr - msw) / (msr + (k - 1) * msw))
    return float((msr - mse) / (msr + (k - 1) * mse + k * (msc - mse) / n))


def boot_ci(fn, *arrays, n=N_BOOT) -> tuple[float, float]:
    """Percentile bootstrap CI of fn(*arrays), resampling rows together."""
    n_obs = len(arrays[0])
    vals = []
    for _ in range(n):
        idx = RNG.integers(0, n_obs, n_obs)
        try:
            vals.append(fn(*[x[idx] for x in arrays]))
        except Exception:
            continue
    return tuple(np.nanpercentile(vals, [2.5, 97.5]))


def shot_mix_residual(d: pd.DataFrame, col: str) -> pd.Series:
    """Residual of col after a linear fit on shooter side and release x, y."""
    X = np.column_stack([np.ones(len(d)), d.shooter_side.eq("left"), d.release_x, d.release_y])
    beta, *_ = np.linalg.lstsq(X, d[col].to_numpy(), rcond=None)
    return d[col] - X @ beta


def reliability(d: pd.DataFrame) -> pd.DataFrame:
    """Three reliability checks per component and for the score.

    1. within_icc   : ICC(2,1) between the two halves of the 0.15 s window
                      (does the measurement agree with itself a few frames later?).
                      Optimistic: the halves share smoothing and are only 0.075 s apart.
       early_window_icc : ICC(2,1) between the release window and a non-overlapping
                      window 0.3-0.45 s before release. Pessimistic: real movement in
                      between counts as "error". The truth sits between the two.
    2. adjacent_r   : odd/even split - correlation between each odd shot and the next
                      even shot (same side only), after regressing out shot location
                      (side + release x, y)
                      (is it a persistent tendency, or new every shot?)
    3. session split: mean of odd shots vs mean of even shots (does the session
                      profile replicate?), as a standardized difference.
    """
    d = d.copy()
    d["score_a"], _ = readiness_score(d, "_a")
    d["score_b"], _ = readiness_score(d, "_b")
    d["score_c"], _ = readiness_score(d, "_c")
    cols = ["stillness_fps", "set_time_s", "squareness_deg", "depth_ft", "centering_ft",
            "ankle_rel", "hip_rel", "readiness"]
    odd = d.iloc[0::2].reset_index(drop=True)
    even = d.iloc[1::2].reset_index(drop=True)
    n_pairs = min(len(odd), len(even))
    odd, even = odd.iloc[:n_pairs], even.iloc[:n_pairs]
    same_side = (odd.shooter_side == even.shooter_side).to_numpy()
    rows = []
    for c in cols:
        row = {"metric": c, "mean": d[c].mean(), "sd": d[c].std()}
        row["mean_ci_low"], row["mean_ci_high"] = boot_ci(np.mean, d[c].to_numpy())
        a_col, b_col = (f"{c}_a", f"{c}_b") if c != "readiness" else ("score_a", "score_b")
        if a_col in d:
            a, b = d[a_col].to_numpy(), d[b_col].to_numpy()
            row["within_icc"] = icc(a, b)
            row["within_icc_ci_low"], row["within_icc_ci_high"] = boot_ci(icc, a, b, n=500)
            c_col, full_col = (f"{c}_c", c) if c != "readiness" else ("score_c", "readiness")
            row["early_window_icc"] = icc(d[c_col].to_numpy(), d[full_col].to_numpy())
        elif c == "set_time_s":  # no half windows; use threshold sensitivity instead
            row["threshold_spearman"] = stats.spearmanr(d.set_time_lo_s, d.set_time_hi_s)[0]
        resid = shot_mix_residual(d, c)
        ro, re_ = resid.iloc[0::2].to_numpy()[:n_pairs][same_side], resid.iloc[1::2].to_numpy()[:n_pairs][same_side]
        r = stats.pearsonr(ro, re_)[0]
        row["adjacent_r"] = r
        row["adjacent_r_ci_low"], row["adjacent_r_ci_high"] = boot_ci(lambda x, y: stats.pearsonr(x, y)[0], ro, re_)
        row["adjacent_spearman_brown"] = 2 * r / (1 + r)
        row["adjacent_icc1"] = icc(ro, re_, "ICC1")
        row["odd_mean"], row["even_mean"] = odd[c].mean(), even[c].mean()
        row["odd_even_diff_sd"] = (odd[c].mean() - even[c].mean()) / d[c].std()
        row["odd_even_p"] = stats.ttest_ind(odd[c], even[c]).pvalue
        rows.append(row)
    sq = d[["square_hips_deg", "square_shoulders_deg"]].to_numpy()
    rows.append({"metric": "squareness: hips vs shoulders method agreement",
                 "within_icc": icc(sq[:, 0], sq[:, 1]),
                 "mean": sq.mean(), "sd": sq.std()})
    rows.append({"metric": "square_hips_deg (alternative)", "mean": d.square_hips_deg.mean(),
                 "sd": d.square_hips_deg.std(),
                 "within_icc": icc(d.square_hips_deg_a.to_numpy(), d.square_hips_deg_b.to_numpy())})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------- plots
def plot_readiness(d: pd.DataFrame, rel: pd.DataFrame, path) -> None:
    import matplotlib.pyplot as plt

    comps = [("stillness_fps", "Hip speed before release (ft/s)"),
             ("set_time_s", "Time set before release (s)"),
             ("squareness_deg", "Off-square angle (deg)"),
             ("depth_ft", "Depth from goal line (ft)"),
             ("centering_ft", "Offset from puck-net line (ft)\n+ short side"),
             ("readiness", "Readiness score (0-100)")]
    colors = {"right": "#2471a3", "left": "#d35400"}
    fig, axes = plt.subplots(3, 3, figsize=(12, 10))
    for ax, (c, label) in zip(axes.flat[:6], comps):
        for side, g in d.groupby("shooter_side"):
            ax.hist(g[c], bins=15, alpha=0.6, color=colors[side], label=f"{side} side")
        ax.set_title(label, fontsize=10)
    axes[0, 0].legend(fontsize=8)
    # split-half scatters: adjacent odd/even shots, and window halves for the score
    n = len(d) // 2
    odd_side = d.shooter_side.iloc[0::2].to_numpy()[:n]
    same = odd_side == d.shooter_side.iloc[1::2].to_numpy()[:n]
    for ax, c in zip(axes[2, :2], ["readiness", "stillness_fps"]):
        r = rel.set_index("metric").loc[c, "adjacent_r"]
        res = shot_mix_residual(d, c).to_numpy()
        ax.scatter(res[0::2][:n][same], res[1::2][:n][same], c=[colors[s] for s in odd_side[same]], s=18)
        ax.axhline(0, color="grey", lw=0.5)
        ax.axvline(0, color="grey", lw=0.5)
        ax.set_xlabel(f"odd shot {c} (residual)")
        ax.set_ylabel(f"next even shot {c} (residual)")
        ax.set_title(f"Split-half (odd vs next even shot): r = {r:.2f}\n(shot-location residuals: ~0 = no carry-over)", fontsize=10)
    ax = axes[2, 2]
    ax.scatter(d.score_a, d.score_b, s=18, color="#555")
    lim = [0, 100]
    ax.plot(lim, lim, ls="--", color="grey", lw=1)
    ax.set_xlabel("score, first 0.075 s")
    ax.set_ylabel("score, last 0.075 s")
    ax.set_title(f"Within-shot: ICC = {rel.set_index('metric').loc['readiness', 'within_icc']:.2f}", fontsize=10)
    for a in axes.flat:
        for s in ["top", "right"]:
            a.spines[s].set_visible(False)
    fig.suptitle("Set-at-Release Readiness: components and reliability (one goalie, 73 shots)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def build(shots=None, frames=None, joints=None, tracks=None, events=None) -> pd.DataFrame:
    """Compute the readiness table (reuses inputs if given)."""
    if shots is None:
        shots, frames, joints = load_all()
    if events is None:
        events = detect_all(frames)
    if tracks is None:
        tracks = goalie_tracks(joints, clean_mask(joints), frames)
    d = measure(events, tracks, shots)
    d["readiness"], z = readiness_score(d)
    for c in z:
        d[f"z_{c}"] = z[c]
    return d


def main() -> None:
    d = build()
    rel = reliability(d)
    d["score_a"], _ = readiness_score(d, "_a")
    d["score_b"], _ = readiness_score(d, "_b")
    DERIVED.mkdir(parents=True, exist_ok=True)
    keep = ["shot_id", "shot_seq", "shooter_side", "speed_fps", "shot_distance_ft", "on_net",
            *COMPONENTS, "square_hips_deg", "square_shoulders_deg", "ankle_w_ft", "hip_h_ft",
            *[c for c in d if c.startswith("z_")], "readiness"]
    d[keep].to_csv(DERIVED / "readiness.csv", index=False)
    (REPO_ROOT / "reports" / "methods").mkdir(parents=True, exist_ok=True)
    rel.to_csv(REPO_ROOT / "reports" / "methods" / "readiness_reliability.csv", index=False)
    plot_readiness(d, rel, FIGURES / "readiness_components.png")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(d[COMPONENTS + ["readiness"]].describe().round(2))
    print(rel.round(3).to_string())
    print("on-net vs readiness:", d.groupby("on_net").readiness.mean().round(1).to_dict())


if __name__ == "__main__":
    main()
