"""Figures for the Beat the Pass report. Called from coach_report.main()."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Arc, Circle, Patch, Rectangle

from .load import CROSSBAR_Z, GOAL_LINE_X, POST_Y
from .positioning import FIXES, NET_IN2, place
from .viewshed import CFG, FIGURES, NET, body_shapes, project_to_net
from .viewshed_plots import _fill, _polys

DPI = 150
GREY, RED, BLUE, LIGHT = "#4a5568", "#d64532", "#2a6fb0", "#b8bcc4"
PART_COLORS = {"angle": "#d64532", "square": "#e9a03b", "depth": "#2a6fb0"}
RNG = np.random.default_rng(11)


def _clean(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def pick_examples(r: pd.DataFrame) -> list[tuple[str, str]]:
    """Three reps for the ghost figure: beaten by the pass, past the angle on the glove side,
    and a long pass he did beat (set at release, smallest gap)."""
    late = r[~r.set_at_release & (r.rink_zone == "inner slot")].nlargest(1, "gap_in2")
    glove = r[(r.goalie_side == "glove") & ~r.shot_id.isin(late.shot_id)].nlargest(1, "gap_angle_pct")
    good = r[r.set_at_release & r.wide_pass]
    good = good.iloc[[good.gap_in2.abs().argmin()]]
    return [(late.shot_id.iloc[0], "Pass beats him"), (glove.shot_id.iloc[0], "Slides past the angle"),
            (good.shot_id.iloc[0], "Beats the pass")]


def fig_ghost(r: pd.DataFrame, inp: pd.DataFrame, path=FIGURES / "ghost_comparison.png") -> None:
    """Shooter's-eye view: his silhouette, the ideal-self ghost and the net only he leaves open."""
    rows = r.set_index("shot_id")
    poses = inp.set_index("shot_id")
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.9))
    for ax, (sid, label) in zip(axes, pick_examples(r)):
        x, s = poses.loc[sid], rows.loc[sid]
        ghost = place(x.pose, x.puck_xy, x.facing, FIXES, s.ideal_depth_ft)
        actual_sh = project_to_net(body_shapes(x.pose, CFG), x.eye)
        ghost_sh = project_to_net(body_shapes(ghost, CFG), x.eye)
        given = NET.difference(actual_sh).intersection(ghost_sh)
        _fill(ax, actual_sh.intersection(NET), color=GREY, alpha=0.85, lw=0)
        _fill(ax, actual_sh.difference(NET), color=GREY, alpha=0.3, lw=0)
        _fill(ax, given, color=RED, alpha=0.9, lw=0)
        for p in _polys(ghost_sh):
            ax.plot(*p.exterior.xy, color=BLUE, lw=1.4, ls="--")
        ax.plot([-POST_Y, -POST_Y, POST_Y, POST_Y], [0, CROSSBAR_Z, CROSSBAR_Z, 0], color="#c53030", lw=3)
        ax.axhline(0, color=LIGHT, lw=1)
        ax.set_xlim(POST_Y + 2.6, -POST_Y - 2.6)       # shooter's left on the left
        ax.set_ylim(-0.3, 6.3)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_visible(False)
        parts = " / ".join(f"{f} {s[f'gap_{f}_pct'] / 100 * NET_IN2:+.0f}" for f in FIXES)
        timing = f"set {s.btp_margin_s:.2f} s before release" if s.set_at_release else \
            f"not set at release ({s.not_set_reason})"
        ax.set_title(f"{label}: {sid[-5:]}, {s.rink_zone}, {s.goalie_side} side\n"
                     f"{s.shot_distance_ft:.0f} ft, {s.angle_off_deg:.1f}° off the line, {timing}\n"
                     f"gives away {s.gap_in2:.0f} in² ({parts})", fontsize=9.5)
    handles = [Patch(color=GREY, alpha=0.85, label="his body at release"),
               Line2D([], [], color=BLUE, ls="--", label="ideal self (same body and stance, on angle, at his usual depth)"),
               Patch(color=RED, label="net he leaves open that the ideal self covers")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.suptitle("Shooter's view at release: where he stands vs his ideal self", fontsize=12)
    fig.tight_layout(rect=(0, 0.06, 1, 0.97))
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def _mean_ci(x: np.ndarray, n: int = 500) -> tuple[float, float, float]:
    boots = [x[RNG.integers(0, len(x), len(x))].mean() for _ in range(n)]
    return x.mean(), *np.percentile(boots, [2.5, 97.5])


def fig_decomposition(r: pd.DataFrame, path=FIGURES / "gap_decomposition.png") -> None:
    """Mean angle / square / depth parts of the gap (in2) with 95% bootstrap CIs."""
    groups = [("All shots", r), ("Inner slot", r[r.rink_zone == "inner slot"]), ("Wide", r[r.rink_zone == "wide"]),
              ("Outer (26+ ft)", r[r.rink_zone == "outer"]), ("Glove side", r[r.goalie_side == "glove"]),
              ("Blocker side", r[r.goalie_side == "blocker"])]
    fig, ax = plt.subplots(figsize=(11, 4.8))
    width = 0.26
    for k, f in enumerate(FIXES):
        stats = [_mean_ci(g[f"gap_{f}_pct"].to_numpy() / 100 * NET_IN2) for _, g in groups]
        m = np.array([s[0] for s in stats])
        err = np.array([[s[0] - s[1], s[2] - s[0]] for s in stats]).T
        ax.bar(np.arange(len(groups)) + (k - 1) * width, m, width, yerr=err, capsize=3,
               color=PART_COLORS[f], label=f, error_kw={"lw": 1, "ecolor": "#333"})
    totals = [g.gap_in2.mean() for _, g in groups]
    ax.scatter(np.arange(len(groups)), totals, marker="D", s=40, color="black", zorder=4, label="total gap")
    ax.axhline(0, color="#555", lw=0.8)
    ax.axvline(3.5, color=LIGHT, lw=1, ls=":")
    ax.set_xticks(np.arange(len(groups)))
    ax.set_xticklabels([f"{name}\n(n={len(g)})" for name, g in groups])
    ax.set_ylabel("net given away per shot (in²)\n+ = he leaves more open than his ideal self")
    ax.set_title("How much net he gives away at release, split into angle and depth (mean, 95% CI)",
                 fontsize=11)
    ax.legend(frameon=False, ncol=4, fontsize=9, loc="upper left")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def fig_btp(r: pd.DataFrame, wide_ft: float, path=FIGURES / "btp_vs_pass.png") -> None:
    """Beat-the-Pass margin against the pass: angle change (left) and how far across it travels (right)."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    marker = {True: "^", False: "o"}
    for ax, col, xlabel in [(axes[0], "pass_angle_change_deg", "angle change forced by the pass (deg, seen from net centre)"),
                            (axes[1], "pass_lateral_ft", "how far across the pass travels (ft)")]:
        for ot in (False, True):
            for wide in (False, True):
                s = r[(r.one_timer == ot) & (r.wide_pass == wide)]
                ax.scatter(s[col], s.btp_margin_s, marker=marker[ot], s=34, alpha=0.85,
                           color=RED if wide else BLUE, edgecolor="white", lw=0.5)
        ax.axhline(0, color="#333", lw=0.9)
        ax.set_xlabel(xlabel)
        _clean(ax)
    axes[0].set_ylabel("Beat-the-Pass margin (s)\n+ = set before release, - = still not set")
    axes[0].text(axes[0].get_xlim()[0], 0.03, "set before the shot", fontsize=8, color="#333", va="bottom")
    axes[0].text(axes[0].get_xlim()[0], -0.03, "not set at release", fontsize=8, color="#333", va="top")
    ax = axes[1]
    ax.axvline(wide_ft, color=LIGHT, ls="--", lw=1)
    for wide, xpos, ha in [(False, wide_ft - 0.5, "right"), (True, wide_ft + 0.5, "left")]:
        s = r[r.wide_pass == wide]
        ax.text(xpos, ax.get_ylim()[1] * 0.92, f"set at release {100 * s.set_at_release.mean():.0f}%\n(n={len(s)})",
                ha=ha, va="top", fontsize=9, color=RED if wide else BLUE)
    handles = [Line2D([], [], marker="o", ls="", color=BLUE, label=f"pass under {wide_ft:.0f} ft across"),
               Line2D([], [], marker="o", ls="", color=RED, label=f"pass {wide_ft:.0f}+ ft across"),
               Line2D([], [], marker="o", ls="", color="#777", label="catch and shoot"),
               Line2D([], [], marker="^", ls="", color="#777", label="one-timer")]
    axes[0].legend(handles=handles, frameon=False, fontsize=8, loc="upper right")
    fig.suptitle("Did he beat the pass? Time set before the shot vs the pass", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def draw_rink(ax) -> None:
    """Offensive zone with the net at the top, seen from the slot (shooter's left on the left)."""
    X = lambda y: -np.asarray(y)        # plot horizontal = -y, vertical = x
    ax.axhline(GOAL_LINE_X, color="#c53030", lw=1.2)
    ax.add_patch(Rectangle((X(POST_Y), GOAL_LINE_X), 2 * POST_Y, 40 / 12, fill=False, ec="#444", lw=1.3))
    th = np.linspace(np.arccos(4 / 6), np.pi - np.arccos(4 / 6), 60)
    cx, cy = 6 * np.cos(th), GOAL_LINE_X - 6 * np.sin(th)
    ax.fill(np.r_[4, cx, -4], np.r_[GOAL_LINE_X, cy, GOAL_LINE_X], color="#cfe3f5", lw=0)
    ax.plot(np.r_[4, cx, -4], np.r_[GOAL_LINE_X, cy, GOAL_LINE_X], color=BLUE, lw=1)
    for fy in (-22, 22):
        ax.add_patch(Circle((X(fy), 69), 15, fill=False, ec="#c53030", lw=0.7, alpha=0.6))
        ax.plot(X(fy), 69, "o", color="#c53030", ms=4)
    ax.text(-27, 91, "his blocker side", fontsize=8, color="#555")
    ax.text(27, 91, "his glove side", fontsize=8, color="#555", ha="right")


def fig_weakness_map(hs: pd.DataFrame, titles: dict, path=FIGURES / "weakness_map_v2.png") -> None:
    colors = {"hot": RED, "cold": BLUE, "ns": LIGHT}
    labels = {"hot": "hot spot (worse than his average, p < .05)", "cold": "cold spot (better, p < .05)",
              "ns": "not significant"}
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.4), sharey=True)
    for ax, (col, title) in zip(axes, titles.items()):
        draw_rink(ax)
        for kind in ("ns", "cold", "hot"):
            s = hs[hs[f"{col}_cluster"] == kind]
            ax.scatter(-s.release_y, s.release_x, s=26 + 18 * s[f"{col}_gi_z"].abs(), color=colors[kind],
                       edgecolor="white", lw=0.6, zorder=3, label=labels[kind])
        n_hot = (hs[f"{col}_cluster"] == "hot").sum()
        ax.set_title(f"{title}\n({n_hot} shots in hot spots)", fontsize=11)
        ax.set_xlim(-32, 32)
        ax.set_ylim(50, 93)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_visible(False)
    handles, labs = axes[0].get_legend_handles_labels()
    fig.legend(handles[::-1], labs[::-1], loc="lower center", ncol=3, fontsize=9, frameon=False)
    fig.suptitle("Weakness map v2: Getis-Ord Gi* hot spots of release points "
                 "(6 nearest neighbours, 999 permutations)", fontsize=12)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def draw_all(r: pd.DataFrame, hs: pd.DataFrame, inp: pd.DataFrame) -> None:
    from .coach_report import HOT_METRICS, WIDE_PASS_FT
    fig_ghost(r, inp)
    fig_decomposition(r)
    fig_btp(r, WIDE_PASS_FT)
    fig_weakness_map(hs, HOT_METRICS)
