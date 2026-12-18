"""Figures for the viewshed module. Run after `python -m creasegis.viewshed`.

PYTHONPATH=src python -m creasegis.viewshed_plots
"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from shapely.geometry import MultiPolygon, Polygon

from .load import CROSSBAR_Z, POST_Y, joint_array, load_all
from .viewshed import CFG, DERIVED, FIGURES, NET, body_shapes, clean_joints, project_to_net, zone_polygons

GOALIE = "#4a5568"   # silhouette
OPEN = "#e8553e"     # exposed net
TARGET = "#1f2937"


def _polys(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]


def _fill(ax, geom, **kw):
    for p in _polys(geom):
        ax.fill(*p.exterior.xy, **kw)
        for hole in p.interiors:
            ax.fill(*hole.xy, color="white")


def shooter_eye_view(ax, frame_joints, eye, target, title=""):
    """Draw the net from the shooter's side: his left (+y) on the left of the image."""
    shapes = body_shapes(frame_joints, CFG)
    shadow = project_to_net(shapes, eye)
    open_area = NET.difference(shadow)
    _fill(ax, shadow, color=GOALIE, alpha=0.35, lw=0)
    _fill(ax, shadow.intersection(NET), color=GOALIE, alpha=0.9, lw=0)
    _fill(ax, open_area, color=OPEN, alpha=0.75, lw=0)
    fh = zone_polygons(shapes, eye, CFG)["five_hole"]
    for p in _polys(fh):
        ax.plot(*p.exterior.xy, color="white", lw=1, ls="--")
    ax.plot([-POST_Y, -POST_Y, POST_Y, POST_Y], [0, CROSSBAR_Z, CROSSBAR_Z, 0], color="#c53030", lw=3)
    ax.axhline(0, color="#a0aec0", lw=1)
    ax.plot(*target, marker="X", ms=11, color=TARGET, mec="white", mew=1.2, zorder=5)
    ax.set_xlim(POST_Y + 2.5, -POST_Y - 2.5)   # inverted: shooter's left on the left
    ax.set_ylim(-0.3, 6.5)
    ax.set_aspect("equal")
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    pct = 100 * open_area.area / NET.area
    ax.set_title(f"{title}\nexposed {pct:.0f}%", fontsize=10)


def fig_examples(release, frames, joints, path):
    r = release.copy()
    picks = [
        r[(r.shot_angle_deg < 15)].nsmallest(1, "shot_distance_ft"),      # central, short
        r.nlargest(1, "exposed_net_pct"),
        r[r.shooter_side == "left"].nlargest(1, "shot_angle_deg"),
        r[r.shooter_side == "right"].nlargest(1, "shot_angle_deg"),
    ]
    labels = ["Central, close", "Most exposed", "Wide, shooter left", "Wide, shooter right"]
    fig, axes = plt.subplots(1, 4, figsize=(14, 4.2))
    for ax, pick, lab in zip(axes, picks, labels):
        row = pick.iloc[0]
        arr = clean_joints(joint_array(joints, row.shot_id))
        fnums = np.sort(frames.loc[frames.shot_id == row.shot_id, "frame"].unique())
        i = int(np.searchsorted(fnums, row.release_frame))
        eye = np.array([row.release_x, row.release_y, max(row.release_z, 0.1)])
        shooter_eye_view(ax, arr[i], eye, (row.goal_y, row.goal_z),
                         f"{lab}: {row.shot_id[-5:]}\n{row.shot_distance_ft:.0f} ft, {row.shot_angle_deg:.0f}°")
    fig.suptitle("Shooter's-eye view at release: goalie shadow (grey), exposed net (red), shot target (X)",
                 fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def fig_distribution(release, path):
    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.hist(release.exposed_net_pct, bins=np.arange(15, 52.5, 2.5), color=OPEN, alpha=0.85, edgecolor="white")
    m, md = release.exposed_net_pct.mean(), release.exposed_net_pct.median()
    ax.axvline(md, color=TARGET, ls="--", lw=1.2)
    ax.text(md + 0.4, ax.get_ylim()[1] * 0.92, f"median {md:.1f}%", fontsize=9)
    ax.set_xlabel("Exposed net at release (%)")
    ax.set_ylabel("Shots")
    ax.set_title(f"Exposed Net % at release, {len(release)} shots (mean {m:.1f}%)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def fig_angle(release, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    # signed angle: positive = shooter's left (+y)
    signed = np.sign(release.release_y) * release.shot_angle_deg
    sc = axes[0].scatter(signed, release.exposed_net_pct, c=release.shot_distance_ft, cmap="viridis", s=28)
    fig.colorbar(sc, ax=axes[0], label="Shot distance (ft)")
    axes[0].axvline(0, color="#a0aec0", lw=1)
    axes[0].set_xlabel("Shot angle (°)   <- shooter's right  |  shooter's left ->")
    axes[0].set_ylabel("Exposed net at release (%)")
    axes[0].set_title("Exposure vs shot angle")
    zones = ["exp_near_high", "exp_far_high", "exp_near_low", "exp_far_low", "exp_five_hole"]
    names = ["Near high", "Far high", "Near low", "Far low", "Five-hole"]
    g = release.groupby("shooter_side")[zones].mean()
    x = np.arange(len(zones))
    for k, (side, col) in enumerate([("left", "#3182ce"), ("right", "#dd6b20")]):
        if side in g.index:
            n = (release.shooter_side == side).sum()
            axes[1].bar(x + (k - 0.5) * 0.38, g.loc[side], 0.38, color=col, label=f"Shooter on {side} (n={n})")
    axes[1].set_xticks(x, names)
    axes[1].set_ylabel("Mean exposed (%) of zone")
    axes[1].set_title("Exposed % by net zone and shooter side\n(near = the post on the shooter's side)")
    axes[1].legend(frameon=False, fontsize=9)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def fig_timeseries(ts, path):
    fig, ax = plt.subplots(figsize=(6.5, 4))
    for _, g in ts.groupby("shot_id"):
        ax.plot(g.t_since_release, g.exposed_net_pct, color="#a0aec0", lw=0.7, alpha=0.6)
    b = ts.assign(tb=(ts.t_since_release * 60).round() / 60).groupby("tb").exposed_net_pct
    med = b.median()[b.count() >= 10]
    ax.plot(med.index, med.values, color=OPEN, lw=2.5, label="median across shots")
    ax.set_xlabel("Time since release (s)")
    ax.set_ylabel("Exposed net (%), from the release point")
    ax.set_title("Does he close the gap before the puck arrives?")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    release = pd.read_csv(DERIVED / "viewshed_release.csv")
    ts = pd.read_csv(DERIVED / "viewshed_timeseries.csv")
    _, frames, joints = load_all()
    fig_examples(release, frames, joints, FIGURES / "viewshed_shooter_eye.png")
    fig_distribution(release, FIGURES / "viewshed_distribution.png")
    fig_angle(release, FIGURES / "viewshed_by_angle.png")
    fig_timeseries(ts, FIGURES / "viewshed_timeseries.png")
    print("figures written to", FIGURES)


if __name__ == "__main__":
    main()
