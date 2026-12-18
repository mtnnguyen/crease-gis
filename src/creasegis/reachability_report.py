"""Figures and summary statistics for the reachability analysis.

Usage:  PYTHONPATH=src python -m creasegis.reachability_report
Writes reports/figures/reach_*.png and prints the numbers quoted in the
methods note (reports/methods/reachability.md).
"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.stats import spearmanr
from shapely.geometry import MultiPolygon

from .load import JOINTS, REPO_ROOT
from .reachability import (GROUPS, J, compute_all, isochrones, net_outline, part_geometries,
                           project, shot_plane)

FIG = REPO_ROOT / "reports" / "figures"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
GROUP_COLORS = {"body": "#257de0", "hands": "#f47230", "feet": "#00b894"}
# sequential blue ramp, dark = reachable soonest (like a travel-time map)
ISO_TIMES = [0.0, 0.1, 0.2, 0.3]
ISO_COLORS = ["#0e3d7e", "#2370cd", "#6aabf1", "#cce3fd"]
BONES = [("LEFT_SHOULDER", "RIGHT_SHOULDER"), ("LEFT_SHOULDER", "LEFT_ELBOW"),
         ("LEFT_ELBOW", "LEFT_WRIST"), ("RIGHT_SHOULDER", "RIGHT_ELBOW"),
         ("RIGHT_ELBOW", "RIGHT_WRIST"), ("LEFT_SHOULDER", "LEFT_HIP"),
         ("RIGHT_SHOULDER", "RIGHT_HIP"), ("LEFT_HIP", "RIGHT_HIP"),
         ("LEFT_HIP", "LEFT_KNEE"), ("LEFT_KNEE", "LEFT_ANKLE"),
         ("RIGHT_HIP", "RIGHT_KNEE"), ("RIGHT_KNEE", "RIGHT_ANKLE"), ("NECK", "NOSE")]


def _style(ax):
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(INK2)
    ax.tick_params(colors=INK2)


def fig_capability(curves: pd.DataFrame):
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True)
    for ax, g in zip(axes, GROUPS):
        c = curves[curves.group == g]
        col = GROUP_COLORS[g]
        ax.fill_between(c.t_s, c.fitted_lo_ft, c.fitted_hi_ft, color=col, alpha=0.25, lw=0,
                        label="fit, 90% bootstrap band")
        ax.plot(c.t_s, c.fitted_ft, color=col, lw=2, label="typical-effort fit d(t)")
        ax.fill_between(c.t_s, c.max_effort_lo_ft, c.max_effort_hi_ft, color=col, alpha=0.12, lw=0)
        ax.plot(c.t_s, c.max_effort_ft, color=col, lw=1.5, ls="-.", label="max-effort curve (pushes)")
        ax.plot(c.t_s, c.planar_q90_ft, "o", ms=4, color=col, mfc="white", mew=1.5,
                label="observed 90th pct (y-z)")
        ax.plot(c.t_s, c.lateral_q90_ft, color=INK2, lw=1, ls="--", label="90th pct lateral (y)")
        ax.plot(c.t_s, c.vertical_q90_ft, color=INK2, lw=1, ls=":", label="90th pct vertical (z)")
        ax.plot(c.t_s, c.planar_median_ft, color=INK2, lw=1, alpha=0.6, label="median (y-z)")
        ax.axvspan(0.145, 0.30, color="#f2f2f2", zorder=0)
        r = c.iloc[0]
        ax.set_title(f"{g}: typical {r.v0_fps:.1f} ft/s; max {r.vmax_fps:.1f} ft/s @ {r.max_acc_fps2:.0f} ft/s²",
                     color=INK, fontsize=11, loc="left")
        ax.set_xlabel("time since release (s)", color=INK2)
        ax.set_ylim(0, 3.0)
        _style(ax)
    axes[0].set_ylabel("distance moved from release position (ft)", color=INK2)
    axes[0].text(0.15, 2.85, "typical puck\nflight window", fontsize=8, color=INK2, va="top")
    axes[2].legend(frameon=False, fontsize=8, loc="upper left", labelcolor=INK)
    fig.suptitle("How far can he get? Capability curves from his own movement after release",
                 color=INK, x=0.01, ha="left", fontsize=13)
    fig.tight_layout()
    fig.savefig(FIG / "reach_capability_curves.png", dpi=160)
    plt.close(fig)


def _fill(ax, geom, **kw):
    polys = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    for p in polys:
        y, z = p.exterior.xy
        ax.fill(y, z, **kw)


def fig_isochrones(res, shot_ids):
    ev = res["events"].set_index("shot_id")
    tb = res["table"].set_index("shot_id")
    fig, axes = plt.subplots(1, len(shot_ids), figsize=(5.2 * len(shot_ids), 5.0))
    for ax, sid in zip(axes, shot_ids):
        r = ev.loc[sid]
        r = r.copy(); r["shot_id"] = sid
        pose, plane_x, d, t_arr, cross = shot_plane(r, res["arrays"][sid], res["frame_lists"][sid])
        geoms = part_geometries(pose, plane_x, d)
        iso = isochrones(geoms, res["caps"], ISO_TIMES)
        for t, col in reversed(list(zip(ISO_TIMES, ISO_COLORS))):
            _fill(ax, iso[t], color=col, lw=0, label="covered at release" if t == 0 else f"reachable by {t:.1f} s")
        # the isochrone for this shot's own arrival time
        arr_iso = isochrones(geoms, res["caps"], [t_arr])[t_arr]
        polys = arr_iso.geoms if isinstance(arr_iso, MultiPolygon) else [arr_iso]
        for k, p in enumerate(polys):
            ax.plot(*p.exterior.xy, color=INK, lw=1.2, ls="--",
                    label="reach when this puck arrives" if k == 0 else None)
        pts = project(pose, plane_x, d)
        for a, b in BONES:
            ax.plot(*zip(pts[J[a]], pts[J[b]]), color="white", lw=1, alpha=0.8)
        net = net_outline(plane_x, d)
        ax.plot(*np.vstack([net, net[:1]]).T, color="#ec4647", lw=2, label="goal mouth (as the puck sees it)")
        ax.axhline(0, color=INK2, lw=1)
        ax.plot(*cross, marker="o", ms=10, color=INK, mec="white", mew=2, zorder=5)
        row = tb.loc[sid]
        ax.annotate("puck crossing", cross, xytext=(10, -14), textcoords="offset points", color=INK, fontsize=9)
        ax.set_title(f"{sid}: margin {row.reaction_margin_s:+.3f} s, difficulty {row.difficulty:.0f}\n"
                     f"{row.speed_fps:.0f} ft/s from {row.shot_distance_ft:.0f} ft, arrives in {t_arr:.2f} s; "
                     f"save part: {row.saving_part}",
                     color=INK, fontsize=10, loc="left")
        ax.set_aspect("equal")
        mid = net[:, 0].mean()
        ax.set_xlim(mid - 5.5, mid + 5.5)
        ax.set_ylim(-0.3, 6.8)
        ax.set_xlabel("lateral position in save plane, y (ft)  (goalie's glove side = left)", color=INK2, fontsize=9)
        _style(ax)
    axes[0].set_ylabel("height, z (ft)", color=INK2)
    axes[-1].legend(frameon=False, fontsize=8, loc="upper right", labelcolor=INK)
    fig.suptitle("Reachability isochrones in the save plane (viewed from behind the goalie)", color=INK,
                 x=0.01, ha="left", fontsize=13)
    fig.tight_layout()
    fig.savefig(FIG / "reach_isochrone_examples.png", dpi=160)
    plt.close(fig)


def fig_difficulty(tb: pd.DataFrame):
    o = tb[tb.on_net]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True)
    for ax, col, lab in zip(axes, ["speed_fps", "shot_distance_ft", "puck_offset_ft"],
                            ["shot speed (ft/s)", "shot distance (ft)",
                             "puck crossing distance from goalie's hip (ft)"]):
        ax.vlines(o[col], o.difficulty_lo, o.difficulty_hi, color="#84b9f3", lw=1.5)
        ax.scatter(o[col], o.difficulty, s=40, color="#257de0", edgecolor="white", lw=1.5, zorder=3)
        rho = spearmanr(o[col], o.difficulty).statistic
        ax.set_title(f"Spearman rho = {rho:+.2f}", color=INK, fontsize=10, loc="left")
        ax.set_xlabel(lab, color=INK2)
        _style(ax)
    axes[0].set_ylabel("Shot Difficulty Index (0-100)", color=INK2)
    fig.suptitle(f"Difficulty vs shot features ({len(o)} on-net shots; bars = 90% bootstrap interval)",
                 color=INK, x=0.01, ha="left", fontsize=13)
    fig.tight_layout()
    fig.savefig(FIG / "reach_difficulty_vs_features.png", dpi=160)
    plt.close(fig)


def summary(res):
    tb = res["table"]
    o = tb[tb.on_net]
    print("\n== capability ==")
    print(res["curves"].groupby("group")[["tau_s", "tau_lo", "tau_hi", "v0_fps", "v0_lo", "v0_hi", "acc_fps2",
                                          "vmax_fps", "vmax_lo", "vmax_hi", "max_acc_fps2",
                                          "max_acc_lo", "max_acc_hi"]].first().round(3).T)
    print("\n== reaction margin (s) ==")
    print(pd.DataFrame({"all": tb.reaction_margin_s.describe(), "on_net": o.reaction_margin_s.describe()}).round(3))
    print("negative margin: all %.1f%%, on-net %.1f%%" % (100 * (tb.reaction_margin_s < 0).mean(),
                                                           100 * (o.reaction_margin_s < 0).mean()))
    print("on-net already covered at release (distance 0): %.1f%%" % (100 * (o.required_distance_ft == 0).mean()))
    print("saving part (on net):", o.saving_part.value_counts().to_dict())
    print("\n== Spearman correlations with difficulty (on-net) ==")
    for col in ["speed_fps", "shot_distance_ft", "arrival_time_s", "pass_lateral_ft",
                "pass_angle_swing_deg", "puck_offset_ft"]:
        r = spearmanr(o[col], o.difficulty)
        print(f"  {col:22s} rho={r.statistic:+.2f}  p={r.pvalue:.3f}")
    fit = smf.ols("reaction_margin_s ~ speed_fps + shot_distance_ft + puck_offset_ft + pass_lateral_ft",
                  data=o).fit()
    print("\n== OLS reaction margin ~ features (on-net) ==")
    print(fit.params.round(4).to_string(), "\nR2 =", round(fit.rsquared, 3))
    print(fit.pvalues.round(3).to_string())
    print("\n== bootstrap stability ==")
    print("median 90%% RM interval width: %.4f s (max %.4f)" % ((tb.rm_hi - tb.rm_lo).median(),
                                                              (tb.rm_hi - tb.rm_lo).max()))
    print("Spearman of on-net difficulty ranks vs point estimate: median %.3f, 5th pct %.3f"
          % (np.median(res["rank_spearman"]), np.quantile(res["rank_spearman"], 0.05)))
    moved = o[o.required_distance_ft > 0]
    print("on-net shots needing movement: %d; their RM interval width median %.4f s"
          % (len(moved), (moved.rm_hi - moved.rm_lo).median()))
    mv = (tb.on_net & (tb.required_distance_ft > 0)).to_numpy()
    base = tb.reaction_margin_s.to_numpy()[mv]
    rho_mv = [spearmanr(base, m).statistic for m in res["margins"][:, mv]]
    print("rank Spearman among those %d movers only: median %.3f, 5th pct %.3f"
          % (mv.sum(), np.median(rho_mv), np.quantile(rho_mv, 0.05)))
    print("max rank interval width (on net): %.0f places" % (o.rank_hi - o.rank_lo).max())
    print("sign of margin stable in >=95%% of resamples: %.1f%% of shots"
          % (100 * ((tb.p_negative_margin <= 0.05) | (tb.p_negative_margin >= 0.95)).mean()))
    print("\n== max-effort scenario ==")
    print(o.rm_max_effort.describe().round(3).to_string())
    print("unsaveable even at max effort: all %.1f%%, on-net %.1f%%; Spearman with typical margin (on-net) %.3f"
          % (100 * tb.unsaveable_max_effort.mean(), 100 * o.unsaveable_max_effort.mean(),
             spearmanr(o.rm_max_effort, o.reaction_margin_s).statistic))
    print("\n== sensitivity: forced 0.1 s reaction delay ==")
    print("negative margin on-net: %.1f%%; Spearman with baseline margin %.3f"
          % (100 * (o.rm_tau100ms < 0).mean(), spearmanr(o.rm_tau100ms, o.reaction_margin_s).statistic))


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    res = compute_all(n_boot=500)
    fig_capability(res["curves"])
    o = res["table"][res["table"].on_net].sort_values("difficulty")
    moved = o[o.required_distance_ft > 0]
    picks = [moved.shot_id.iloc[0], moved.shot_id.iloc[len(moved) // 2], o.shot_id.iloc[-1]]
    fig_isochrones(res, picks)
    fig_difficulty(res["table"])
    summary(res)
    print("\nisochrone examples:", picks)


if __name__ == "__main__":
    main()
