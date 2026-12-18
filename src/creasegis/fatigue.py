"""Fatigue and consistency across the session, controlling for shot mix and tracking drift.

The trap: shots 1-41 come from the right side and 42-81 from the left, so any
raw "trend over the session" is mixed up with "he faced different shots".
We therefore model each movement feature as

    feature ~ shot_seq + shooter_side + speed_fps + shot_distance_ft + scale_index

with HC3 (heteroskedasticity-robust) standard errors. Because side is in the
model, the shot_seq slope is estimated *within* each side block. scale_index
(from quality.py) is the per-shot skeleton scale; if tracking slowly stretched
the skeleton, it would show up here rather than in shot_seq. A second model lets
the slope differ by side (shot_seq x side).

Effects are reported as the change over 40 shots (about half the session), in
raw units and in SDs of the feature, with 95 % CIs and Benjamini-Hochberg
adjusted p-values across features.

Run: ``PYTHONPATH=src python -m creasegis.fatigue``   (after quality + readiness)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.signal import savgol_filter
from statsmodels.stats.multitest import multipletests

from . import readiness
from .events import detect_all
from .load import REPO_ROOT, load_all
from .quality import DERIVED, FIGURES, FPS, clean_mask
from .tracks import goalie_tracks

METHODS = REPO_ROOT / "reports" / "methods"
POST_WINDOW = int(0.6 * FPS)     # frames after release we look at for the save movement
SET_WINDOW = (30, 12)            # frames before release used for "set" hip height (0.5-0.2 s)
RECOVER_TOL = 0.15               # ft below set height that counts as "back up"
PER = 40                         # report slopes per 40 shots

FEATURES = {
    "peak_lat_speed_fps": "Peak lateral hip speed after release (ft/s)",
    "drop_time_s": "Butterfly drop timing vs release (s, - = early)",
    "drop_depth_ft": "Butterfly drop depth (ft)",
    "recovery_time_s": "Time from lowest point back to set height (s)",
    "log_jerk": "Hip jerk after release (log10 ft/s^3, higher = less smooth)",
    "stillness_fps": "Hip speed before release (ft/s)",
    "set_time_s": "Time set before release (s)",
    "squareness_deg": "Off-square angle at release (deg)",
    "depth_ft": "Depth at release (ft)",
    "readiness": "Readiness score (0-100)",
}
COVARIATES = "C(shooter_side) + speed_fps + shot_distance_ft + scale_index"


def movement_features(events: pd.DataFrame, tracks: dict) -> pd.DataFrame:
    """Per-shot save-movement features from the smoothed hip track."""
    rows = []
    for _, e in events.iterrows():
        tr = tracks[e.shot_id]
        r = int(e.release_frame)
        t = tr.t
        post = tr.loc[r:r + POST_WINDOW]
        set_h = tr.MID_HIP_z.loc[r - SET_WINDOW[0]:r - SET_WINDOW[1]].median()
        low_f = post.MID_HIP_z.idxmin()
        low_h = post.MID_HIP_z.min()
        # drop timing: first frame (from 0.5 s before release) below the halfway height
        mid_h = (set_h + low_h) / 2
        seg = tr.MID_HIP_z.loc[r - SET_WINDOW[0]:low_f]
        below = seg.index[seg <= mid_h]
        drop_t = float(t[below[0]] - t[r]) if len(below) else np.nan
        # recovery: first frame after the low point back within RECOVER_TOL of set height
        after = tr.MID_HIP_z.loc[low_f:]
        up = after.index[after >= set_h - RECOVER_TOL]
        recov = float(t[up[0]] - t[low_f]) if len(up) else np.nan
        # jerk: third derivative of the hip position = second derivative of velocity
        jerks = []
        for c in "xyz":
            v = tr[f"MID_HIP_{c}_v"].interpolate(limit_area="inside").bfill().ffill().to_numpy()
            jerks.append(savgol_filter(v, 15, 3, deriv=2, delta=1 / FPS))
        jerk = np.sqrt(sum(j ** 2 for j in jerks))
        jerk_post = pd.Series(jerk, index=tr.index).loc[r:r + POST_WINDOW]
        rows.append({
            "shot_id": e.shot_id,
            "peak_lat_speed_fps": float(post.MID_HIP_y_v.abs().max()),
            "set_hip_height_ft": float(set_h),
            "drop_depth_ft": float(set_h - low_h),
            "drop_time_s": drop_t,
            "recovery_time_s": recov,
            "recovered": len(up) > 0,
            "log_jerk": float(np.log10(np.mean(jerk_post ** 2)) / 2),  # log10 RMS jerk
        })
    return pd.DataFrame(rows)


def fit_trend(d: pd.DataFrame, y: str) -> dict:
    """Raw, adjusted and side-specific shot_seq slopes for one feature."""
    sub = d.dropna(subset=[y])
    sd = sub[y].std()
    raw = smf.ols(f"{y} ~ shot_seq", data=sub).fit(cov_type="HC3")
    adj = smf.ols(f"{y} ~ shot_seq + {COVARIATES}", data=sub).fit(cov_type="HC3")
    inter = smf.ols(f"{y} ~ shot_seq * C(shooter_side) + speed_fps + shot_distance_ft + scale_index",
                    data=sub).fit(cov_type="HC3")
    b, (lo, hi) = adj.params["shot_seq"], adj.conf_int().loc["shot_seq"]
    # sensitivity: same model without the drift covariate
    nod = smf.ols(f"{y} ~ shot_seq + C(shooter_side) + speed_fps + shot_distance_ft", data=sub).fit(cov_type="HC3")
    # side-specific slopes from the interaction model (reference level = left)
    names = inter.params.index
    int_name = [n for n in names if n.startswith("shot_seq:")][0]
    slope_left = inter.params["shot_seq"]
    cov = inter.cov_params()
    slope_right = slope_left + inter.params[int_name]
    se_right = np.sqrt(cov.loc["shot_seq", "shot_seq"] + cov.loc[int_name, int_name]
                       + 2 * cov.loc["shot_seq", int_name])
    return {
        "feature": y, "n": len(sub), "mean": sub[y].mean(), "sd": sd,
        "raw_change_per40": PER * raw.params["shot_seq"],
        "raw_ci_low": PER * raw.conf_int().loc["shot_seq", 0],
        "raw_ci_high": PER * raw.conf_int().loc["shot_seq", 1],
        "raw_p": raw.pvalues["shot_seq"],
        "adj_change_per40": PER * b, "adj_ci_low": PER * lo, "adj_ci_high": PER * hi,
        "adj_change_per40_sd": PER * b / sd, "adj_ci_low_sd": PER * lo / sd, "adj_ci_high_sd": PER * hi / sd,
        "adj_p": adj.pvalues["shot_seq"],
        "nodrift_change_per40": PER * nod.params["shot_seq"], "nodrift_p": nod.pvalues["shot_seq"],
        "side_left_minus_right": adj.params.get("C(shooter_side)[T.right]", np.nan) * -1,
        "drift_coef_p": adj.pvalues["scale_index"],
        "slope_right_per40": PER * slope_right, "slope_right_se_per40": PER * se_right,
        "slope_left_per40": PER * slope_left, "slope_left_se_per40": PER * np.sqrt(cov.loc["shot_seq", "shot_seq"]),
        "interaction_p": inter.pvalues[int_name],
        "adj_r2": adj.rsquared_adj,
    }


def plot_trends(d: pd.DataFrame, res: pd.DataFrame, path) -> None:
    """Top row: raw feature vs shot order. Bottom: after removing shot mix and drift."""
    import matplotlib.pyplot as plt

    show = ["peak_lat_speed_fps", "drop_time_s", "recovery_time_s", "log_jerk", "stillness_fps", "readiness"]
    colors = d.shooter_side.map({"right": "#2471a3", "left": "#d35400"})
    fig, axes = plt.subplots(2, len(show), figsize=(3.3 * len(show), 6.5), sharex=True)
    for k, y in enumerate(show):
        sub = d.dropna(subset=[y])
        c = colors[sub.index]
        ax = axes[0, k]
        ax.axvspan(41.5, 82, color="#fdebd0", zorder=0)
        ax.scatter(sub.shot_seq, sub[y], c=c, s=14)
        raw = np.polyfit(sub.shot_seq, sub[y], 1)
        xs = np.array([1, 81])
        ax.plot(xs, np.polyval(raw, xs), color="black", ls="--", lw=1)
        ax.set_title(FEATURES[y], fontsize=8.5)
        # adjusted: residual from the covariate-only model, plus the fitted seq slope
        base = smf.ols(f"{y} ~ {COVARIATES}", data=sub).fit()
        adj_y = base.resid + sub[y].mean()
        ax = axes[1, k]
        ax.axvspan(41.5, 82, color="#fdebd0", zorder=0)
        ax.scatter(sub.shot_seq, adj_y, c=c, s=14)
        r = res.set_index("feature").loc[y]
        slope = r.adj_change_per40 / PER
        x0 = sub.shot_seq.mean()
        ax.plot(xs, sub[y].mean() + slope * (xs - x0), color="black", lw=1.5)
        lo, hi = r.adj_ci_low / PER, r.adj_ci_high / PER
        band_x = np.linspace(1, 81, 50)
        ax.fill_between(band_x, sub[y].mean() + np.minimum(lo, hi) * (band_x - x0),
                        sub[y].mean() + np.maximum(lo, hi) * (band_x - x0), color="grey", alpha=0.25)
        ax.set_title(f"adjusted: {r.adj_change_per40_sd:+.2f} SD / 40 shots\n"
                     f"[{r.adj_ci_low_sd:+.2f}, {r.adj_ci_high_sd:+.2f}], q = {r.adj_q:.2f}", fontsize=8.5)
        ax.set_xlabel("shot order")
    axes[0, 0].set_ylabel("raw")
    axes[1, 0].set_ylabel("after shot mix + drift")
    for a in axes.flat:
        for s in ["top", "right"]:
            a.spines[s].set_visible(False)
    fig.suptitle("Within-session change: raw (dashed) vs adjusted for shot mix and tracking drift. "
                 "Blue = right-side shots (1-41), orange band = left-side shots (42-81)", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    shots, frames, joints = load_all()
    events = detect_all(frames)
    tracks = goalie_tracks(joints, clean_mask(joints), frames)
    ready = readiness.build(shots, frames, joints, tracks, events)
    quality = pd.read_csv(DERIVED / "quality_by_shot.csv")[["shot_id", "scale_index", "glitch_rate"]]
    d = (movement_features(events, tracks)
         .merge(ready[["shot_id", "shot_seq", "shooter_side", "speed_fps", "shot_distance_ft",
                       "stillness_fps", "set_time_s", "squareness_deg", "depth_ft", "centering_ft",
                       "readiness"]], on="shot_id")
         .merge(quality, on="shot_id")
         .sort_values("shot_seq").reset_index(drop=True))
    res = pd.DataFrame([fit_trend(d, y) for y in FEATURES])
    res["adj_q"] = multipletests(res.adj_p, method="fdr_bh")[1]
    d.to_csv(DERIVED / "fatigue_features.csv", index=False)
    METHODS.mkdir(parents=True, exist_ok=True)
    res.to_csv(METHODS / "fatigue_results.csv", index=False)
    plot_trends(d, res, FIGURES / "fatigue_trends.png")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(d.describe().round(2).T)
    print(res[["feature", "n", "raw_change_per40", "raw_p", "adj_change_per40", "adj_ci_low", "adj_ci_high",
               "adj_change_per40_sd", "adj_ci_low_sd", "adj_ci_high_sd", "adj_p", "adj_q",
               "interaction_p", "drift_coef_p", "nodrift_change_per40", "nodrift_p"]].round(3).to_string())
    print("corr(shot_seq, side) =", round(np.corrcoef(d.shot_seq, d.shooter_side.eq("left"))[0, 1], 2))
    print("recovered:", d.recovered.sum(), "/", len(d))


if __name__ == "__main__":
    main()
