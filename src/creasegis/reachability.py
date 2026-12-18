"""Reachability isochrones, Reaction Margin and Shot Difficulty.

The GIS idea: an isochrone is the area you can reach within a travel time.
Here the "map" is the save plane (a vertical plane in front of the net) and
the "traveller" is the goalie's body. For every shot we ask: by the time the
puck reaches the plane, could any part of him have got to where it crosses?

Steps
-----
1. capability_curves : how far each body-part group (body centre, hands, feet)
   actually moved after release, as a 90th-percentile envelope over shots,
   fitted by d(t) = delay tau, then start speed v0 + acceleration up to vmax.
   A second "max-effort" curve uses his fastest pushes anywhere in the session.
2. isochrones        : shapely polygons in the save plane of what he covers
   at release (equipment footprint) and what he can reach by time t.
3. reaction_margin   : puck arrival time minus the fastest time any part
   needs to reach the puck's crossing point.
4. difficulty        : logistic transform of reaction margin to 0-100.
5. compute_all       : everything above + bootstrap reliability, writes CSVs.

Coordinates: feet, seconds; origin centre ice, +x toward the net, +z up.
The goalie faces -x, so his LEFT side is -y.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit
from scipy.signal import savgol_filter
from scipy.stats import spearmanr
from shapely.geometry import LineString, MultiPoint, Point
from shapely.ops import unary_union

from .events import detect_all
from .load import CROSSBAR_Z, GOAL_LINE_X, JOINTS, POST_Y, REPO_ROOT, joint_array, load_all

FPS = 60
J = {n: i for i, n in enumerate(JOINTS)}
WINDOW_S = 0.6          # look this long after release
FIT_MAX_S = 0.30        # fit only while shots are still in flight (max flight ~0.30 s)
QUANTILE = 0.90         # "what he does when he really has to move"
PUCK_R = 0.125          # puck is 3 in across
DIFF_SCALE_S = 0.075    # logistic scale of the difficulty index (seconds)
SENS_TAU_S = 0.10       # reaction delay used in the sensitivity check

# Capability groups: which joints we measure movement with.
GROUPS = {
    "body": ["MID_HIP"],
    "hands": ["LEFT_WRIST", "RIGHT_WRIST"],
    "feet": ["LEFT_ANKLE", "RIGHT_ANKLE"],
}

# Body parts that can stop a puck, the capability group that drives each one,
# and an equipment half-width (ft) added around the tracked joints.
# Assumption: regular-catch goalie (glove on LEFT hand), the most common setup.
PARTS = {
    "glove": ("hands", 0.50),      # glove ~12 in across, centred on the wrist
    "blocker": ("hands", 0.45),    # blocker ~15 x 8 in
    "left_pad": ("feet", 0.45),    # pads ~11 in wide, knee to ice
    "right_pad": ("feet", 0.45),
    "body": ("body", 0.35),        # torso + head hull, chest protector padding
}


# ---------------------------------------------------------------- cleaning
def clean_joints(arr: np.ndarray, max_dev_ft: float = 0.5) -> np.ndarray:
    """Remove tracking glitches: points more than `max_dev_ft` from a 7-frame
    rolling median are set to NaN and linearly interpolated."""
    out = arr.copy()
    n = arr.shape[0]
    for k in range(arr.shape[1]):
        df = pd.DataFrame(arr[:, k, :])
        med = df.rolling(7, center=True, min_periods=1).median()
        bad = np.linalg.norm(df.to_numpy() - med.to_numpy(), axis=1) > max_dev_ft
        df[bad] = np.nan
        out[:, k, :] = df.interpolate(limit_direction="both").to_numpy()
    assert out.shape[0] == n
    return out


def load_inputs():
    """Load data, detect shots, and return events plus cleaned joint arrays."""
    shots, frames, joints = load_all()
    events = detect_all(frames)
    arrays, frame_lists = {}, {}
    for sid in shots.shot_id:
        arrays[sid] = clean_joints(joint_array(joints, sid))
        frame_lists[sid] = sorted(frames.loc[frames.shot_id == sid, "frame"])
    return shots, frames, events, arrays, frame_lists


# ------------------------------------------------------- capability model
@dataclass
class Capability:
    tau: float   # reaction delay (s)
    v0: float    # speed he can already move at once he reacts (ft/s)
    acc: float   # acceleration (ft/s^2)
    vmax: float  # top speed (ft/s)

    def reach(self, t):
        """Distance (ft) reachable by time t after release."""
        return reach_model(np.asarray(t, float), self.tau, self.v0, self.acc, self.vmax)

    def time_to(self, d):
        """Inverse of reach: time needed to cover distance d (0 if d <= 0)."""
        d = np.maximum(np.asarray(d, float), 0)
        v0 = min(self.v0, self.vmax)
        t_acc = (self.vmax - v0) / self.acc               # time spent accelerating
        d_acc = v0 * t_acc + 0.5 * self.acc * t_acc**2    # distance covered meanwhile
        s = np.where(d <= d_acc,
                     (np.sqrt(v0**2 + 2 * self.acc * d) - v0) / self.acc,
                     t_acc + (d - d_acc) / self.vmax)
        return np.where(d <= 0, 0.0, self.tau + s)


def reach_model(t, tau, v0, acc, vmax):
    """d(t): still for tau, then start at v0 and accelerate at acc until vmax."""
    s = np.clip(t - tau, 0, None)
    v0 = min(v0, vmax)
    t_acc = (vmax - v0) / acc
    return np.where(s < t_acc, v0 * s + 0.5 * acc * s**2,
                    v0 * t_acc + 0.5 * acc * t_acc**2 + vmax * (s - t_acc))


def release_displacements(events, arrays, frame_lists):
    """Per shot and joint, displacement from the release position over the
    next WINDOW_S seconds. Returns {group: array (n_tracks, n_t, 3)} where the
    last axis is (|dy|, |dz|, planar yz distance)."""
    n_t = int(WINDOW_S * FPS) + 1
    out = {g: [] for g in GROUPS}
    for _, r in events.iterrows():
        A = arrays[r.shot_id]
        i = frame_lists[r.shot_id].index(r.release_frame)
        if i + n_t > len(A):
            continue
        for g, names in GROUPS.items():
            for name in names:
                d = A[i:i + n_t, J[name]] - A[i, J[name]]
                out[g].append(np.c_[np.abs(d[:, 1]), np.abs(d[:, 2]), np.hypot(d[:, 1], d[:, 2])])
    return {g: np.array(v) for g, v in out.items()}


def peak_motion(arrays):
    """Per sequence and group, the peak smoothed y-z speed and acceleration
    anywhere in the sequence. This is where his hard lateral pushes during
    the corner pass show up. Returns {group: array (n_tracks, 2)}."""
    out = {g: [] for g in GROUPS}
    for A in arrays.values():
        for g, names in GROUPS.items():
            for name in names:
                p = savgol_filter(A[:, J[name], 1:], 9, 2, axis=0)  # ~0.15 s window
                v = np.gradient(p, 1 / FPS, axis=0)
                speed = np.hypot(v[:, 0], v[:, 1])
                acc = np.gradient(savgol_filter(speed, 9, 2), 1 / FPS)
                out[g].append((np.nanmax(speed), np.nanmax(acc)))
    return {g: np.array(v) for g, v in out.items()}


def fit_capability(disp: np.ndarray, peaks: np.ndarray) -> tuple[Capability, Capability]:
    """Two curves per group, same model form:

    typical : tau, v0 and acc least-squares fitted to the 90th-percentile
              displacement envelope after release (0-0.30 s); vmax capped at
              the 90th percentile of his session-wide peak speeds.
    max     : same tau and v0, but accelerating at the 90th percentile of his
              session-wide peak accelerations (what he has shown he CAN do).
    """
    t = np.arange(disp.shape[1]) / FPS
    env = np.quantile(disp[:, :, 2], QUANTILE, axis=0)
    vmax = float(np.quantile(peaks[:, 0], QUANTILE))
    a_max = float(np.quantile(peaks[:, 1], QUANTILE))
    m = t <= FIT_MAX_S
    (tau, v0, acc), _ = curve_fit(lambda tt, tau, v0, acc: reach_model(tt, tau, v0, acc, vmax),
                                  t[m], env[m], p0=[0.02, 2.0, 5.0],
                                  bounds=([0, 0, 0.01], [0.25, vmax, 200]))
    return Capability(float(tau), float(v0), float(acc), vmax), Capability(float(tau), float(v0), a_max, vmax)


def capability_curves(events, arrays, frame_lists):
    """Fit the capability model for each group.
    Returns (typical caps, max-effort caps, tidy curves DataFrame, raw inputs)."""
    disp = release_displacements(events, arrays, frame_lists)
    peaks = peak_motion(arrays)
    caps, caps_max, rows = {}, {}, []
    t = np.arange(int(WINDOW_S * FPS) + 1) / FPS
    for g in GROUPS:
        cap, cmax = fit_capability(disp[g], peaks[g])
        caps[g], caps_max[g] = cap, cmax
        q = lambda k: np.quantile(disp[g][:, :, k], QUANTILE, axis=0)
        rows.append(pd.DataFrame({
            "group": g, "t_s": t,
            "lateral_q90_ft": q(0), "vertical_q90_ft": q(1), "planar_q90_ft": q(2),
            "planar_median_ft": np.median(disp[g][:, :, 2], axis=0),
            "fitted_ft": cap.reach(t), "max_effort_ft": cmax.reach(t),
            "tau_s": cap.tau, "v0_fps": cap.v0, "acc_fps2": cap.acc, "vmax_fps": cap.vmax,
            "max_acc_fps2": cmax.acc,
        }))
    return caps, caps_max, pd.concat(rows, ignore_index=True), disp, peaks


# ----------------------------------------------------------- save plane
def project(points: np.ndarray, plane_x: float, d: np.ndarray) -> np.ndarray:
    """Project 3D points onto the plane x = plane_x along the shot direction d,
    i.e. what the puck 'sees'. Returns (n, 2) array of (y, z)."""
    s = (plane_x - points[:, 0]) / d[0]
    return points[:, 1:] + s[:, None] * d[1:]


def part_geometries(pose: np.ndarray, plane_x: float, d: np.ndarray) -> dict:
    """Equipment footprint of each part in the save plane at release
    (puck radius included, so 'touching' means the puck is stopped)."""
    P = lambda *names: project(np.array([pose[J[n]] for n in names]), plane_x, d)
    geoms = {}
    for side, part in [("LEFT", "left_pad"), ("RIGHT", "right_pad")]:
        knee, ankle = P(f"{side}_KNEE", f"{side}_ANKLE")
        toe = np.array([ankle[0], 0.0])                     # pad runs down to the ice
        geoms[part] = LineString([knee, ankle, toe])
    geoms["glove"] = Point(P("LEFT_WRIST")[0])
    geoms["blocker"] = Point(P("RIGHT_WRIST")[0])
    geoms["body"] = MultiPoint(P("LEFT_SHOULDER", "RIGHT_SHOULDER", "LEFT_HIP",
                                 "RIGHT_HIP", "NECK", "NOSE")).convex_hull
    return {k: g.buffer(PARTS[k][1] + PUCK_R) for k, g in geoms.items()}


def shot_plane(r, A: np.ndarray, frame_list: list):
    """Save-plane setup for one shot: plane x, shot direction, release pose,
    puck arrival time (s after release) and crossing point (y, z)."""
    pose = A[frame_list.index(r.release_frame)]
    plane_x = float(pose[J["MID_HIP"], 0])
    d = np.array([r.dir_x, r.dir_y, r.dir_z])
    vx = r.speed_fps * r.dir_x
    t_arr = (plane_x - r.release_x) / vx
    cross = np.array([r.release_y + r.speed_fps * r.dir_y * t_arr,
                      max(r.release_z + r.speed_fps * r.dir_z * t_arr, 0.0)])
    return pose, plane_x, d, float(t_arr), cross


def isochrones(geoms: dict, caps: dict, times=(0.0, 0.1, 0.2, 0.3)) -> dict:
    """Reach region by time t = union over parts of (footprint buffered by
    that part's reachable distance d(t)). Returns {t: shapely polygon}."""
    return {t: unary_union([g.buffer(float(caps[PARTS[k][0]].reach(t)))
                            for k, g in geoms.items()]) for t in times}


def net_outline(plane_x: float, d: np.ndarray):
    """The goal mouth projected onto the save plane along the shot direction."""
    corners = np.array([[GOAL_LINE_X, -POST_Y, 0], [GOAL_LINE_X, POST_Y, 0],
                        [GOAL_LINE_X, POST_Y, CROSSBAR_Z], [GOAL_LINE_X, -POST_Y, CROSSBAR_Z]])
    return project(corners, plane_x, d)


def reaction_margin(dists: dict, t_arr: float, caps: dict):
    """Reaction margin = arrival time - fastest time any part can reach the
    crossing point. Returns (margin_s, saving_part, time_needed_s)."""
    need = {k: float(caps[PARTS[k][0]].time_to(dist)) for k, dist in dists.items()}
    # ties (several parts already covering the point) go to the part that
    # covers it most deeply, i.e. the most negative signed distance
    best = min(need, key=lambda k: (need[k], dists[k]))
    return t_arr - need[best], best, need[best]


def signed_distance(geom, pt: Point) -> float:
    """Distance from pt to geom; negative (depth) if pt is already inside."""
    return -geom.boundary.distance(pt) if geom.contains(pt) else geom.distance(pt)


def difficulty(margin_s):
    """Shot Difficulty Index 0-100: 100 / (1 + exp(margin / 0.075 s)).
    Margin 0 -> 50; margin +0.15 s -> 12; margin -0.15 s -> 88."""
    return 100 / (1 + np.exp(np.asarray(margin_s) / DIFF_SCALE_S))


# --------------------------------------------------------------- driver
def shot_table(events, frames, arrays, frame_lists, caps):
    """One row per shot with geometry, reaction margin and context features."""
    rows, dist_rows = [], []
    for _, r in events.iterrows():
        A = arrays[r.shot_id]
        pose, plane_x, d, t_arr, cross = shot_plane(r, A, frame_lists[r.shot_id])
        geoms = part_geometries(pose, plane_x, d)
        dists = {k: signed_distance(g, Point(cross)) for k, g in geoms.items()}
        rm, part, t_need = reaction_margin(dists, t_arr, caps)
        hip = project(pose[[J["MID_HIP"]]], plane_x, d)[0]
        puck = frames[(frames.shot_id == r.shot_id) & frames.puck_y.notna()].sort_values("frame")
        start_y = float(puck.puck_y.iloc[0])           # pass starts in the corner
        rows.append({
            "shot_id": r.shot_id, "plane_x": plane_x, "arrival_time_s": t_arr,
            "cross_y": cross[0], "cross_z": cross[1],
            "required_distance_ft": max(dists[part], 0.0),
            "required_speed_fps": max(dists[part], 0.0) / t_arr,
            "time_needed_s": t_need, "reaction_margin_s": rm,
            "difficulty": float(difficulty(rm)), "saving_part": part,
            "pass_lateral_ft": abs(r.release_y - start_y),
            "pass_angle_swing_deg": abs(np.degrees(np.arctan2(r.release_y, GOAL_LINE_X - r.release_x)
                                                   - np.arctan2(start_y, GOAL_LINE_X - puck.puck_x.iloc[0]))),
            "puck_offset_ft": float(np.hypot(*(cross - hip))),
            "speed_fps": r.speed_fps,
            "shot_distance_ft": float(np.hypot(GOAL_LINE_X - r.release_x, r.release_y)),
            "on_net": bool(r.on_net),
        })
        dist_rows.append(dists | {"shot_id": r.shot_id, "t_arr": t_arr})
    return pd.DataFrame(rows), pd.DataFrame(dist_rows)


def bootstrap(disp, peaks, dist_df, n_boot=500, seed=7):
    """Resample shots with replacement (and, separately, sequences for the
    peak speed/acceleration), refit both curves, recompute every margin.
    Returns (typical margins (n_boot, n_shots), max-effort margins, params)."""
    rng = np.random.default_rng(seed)
    n_shot = disp["body"].shape[0]               # body has one track per shot
    n_seq = peaks["body"].shape[0]               # and one per sequence
    margins, margins_max, params = [], [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n_shot, n_shot)
        seq = rng.integers(0, n_seq, n_seq)
        caps, caps_max = {}, {}
        for g in GROUPS:
            per = disp[g].shape[0] // n_shot     # tracks per shot (1 or 2), stored in order
            tr = (idx[:, None] * per + np.arange(per)).ravel()
            pk = (seq[:, None] * per + np.arange(per)).ravel()
            caps[g], caps_max[g] = fit_capability(disp[g][tr], peaks[g][pk])
        params.append((caps, caps_max))
        margins.append(margins_for(dist_df, caps))
        margins_max.append(margins_for(dist_df, caps_max))
    return np.array(margins), np.array(margins_max), params


def margins_for(dist_df: pd.DataFrame, caps: dict) -> np.ndarray:
    """Reaction margin of every shot for a given set of capability curves."""
    need = np.min([caps[PARTS[k][0]].time_to(dist_df[k].to_numpy()) for k in PARTS], axis=0)
    return dist_df.t_arr.to_numpy() - need


def compute_all(n_boot: int = 500, write: bool = True):
    """Run the full pipeline and write data/derived/*.csv."""
    shots, frames, events, arrays, frame_lists = load_inputs()
    caps, caps_max, curves, disp, peaks = capability_curves(events, arrays, frame_lists)
    table, dist_df = shot_table(events, frames, arrays, frame_lists, caps)
    margins, margins_max, params = bootstrap(disp, peaks, dist_df, n_boot)
    # max-effort scenario: negative here = unsaveable even at his best observed burst
    table["rm_max_effort"] = margins_for(dist_df, caps_max)
    table["rm_max_lo"] = np.quantile(margins_max, 0.05, axis=0)
    table["rm_max_hi"] = np.quantile(margins_max, 0.95, axis=0)
    table["unsaveable_max_effort"] = table.rm_max_effort < 0
    # sensitivity: force a textbook 0.1 s reaction delay on the typical curves
    slow = {g: Capability(SENS_TAU_S, c.v0, c.acc, c.vmax) for g, c in caps.items()}
    table["rm_tau100ms"] = margins_for(dist_df, slow)

    table["rm_lo"] = np.quantile(margins, 0.05, axis=0)
    table["rm_hi"] = np.quantile(margins, 0.95, axis=0)
    table["p_negative_margin"] = (margins < 0).mean(axis=0)
    # A shot that misses the net needs no save, so the difficulty index is
    # only reported for on-net shots; the "would-be" value is kept separately.
    on = table.on_net.to_numpy()
    table["difficulty_if_on_net"] = table.difficulty
    table.loc[~on, "difficulty"] = np.nan
    diffs = difficulty(margins[:, on])
    table.loc[on, "difficulty_lo"] = np.quantile(diffs, 0.05, axis=0)
    table.loc[on, "difficulty_hi"] = np.quantile(diffs, 0.95, axis=0)
    base_rank = table.loc[on, "difficulty"].rank(ascending=False).to_numpy()
    ranks = np.array([pd.Series(d).rank(ascending=False).to_numpy() for d in diffs])
    rhos = np.array([spearmanr(base_rank, r).statistic for r in ranks])
    table.loc[on, "difficulty_rank"] = base_rank
    table.loc[on, "rank_lo"] = np.quantile(ranks, 0.05, axis=0)
    table.loc[on, "rank_hi"] = np.quantile(ranks, 0.95, axis=0)

    # bootstrap bands for the capability curves
    t = np.arange(int(WINDOW_S * FPS) + 1) / FPS
    for g in GROUPS:
        sel = curves.group == g
        for k, label in [(0, "fitted"), (1, "max_effort")]:
            band = np.array([p[k][g].reach(t) for p in params])
            curves.loc[sel, f"{label}_lo_ft"] = np.quantile(band, 0.05, axis=0)
            curves.loc[sel, f"{label}_hi_ft"] = np.quantile(band, 0.95, axis=0)
        for name in ["tau", "v0", "acc", "vmax"]:
            vals = [getattr(p[0][g], name) for p in params]
            curves.loc[sel, f"{name}_lo"] = np.quantile(vals, 0.05)
            curves.loc[sel, f"{name}_hi"] = np.quantile(vals, 0.95)
        vals = [p[1][g].acc for p in params]
        curves.loc[sel, "max_acc_lo"] = np.quantile(vals, 0.05)
        curves.loc[sel, "max_acc_hi"] = np.quantile(vals, 0.95)

    if write:
        out = REPO_ROOT / "data" / "derived"
        out.mkdir(parents=True, exist_ok=True)
        cols = ["shot_id", "plane_x", "arrival_time_s", "required_distance_ft", "required_speed_fps",
                "reaction_margin_s", "rm_lo", "rm_hi", "difficulty", "saving_part", "pass_lateral_ft"]
        extra = [c for c in table.columns if c not in cols]
        table[cols + extra].round(4).to_csv(out / "reachability.csv", index=False)
        curves.round(4).to_csv(out / "capability_curves.csv", index=False)
    return {"table": table, "curves": curves, "caps": caps, "caps_max": caps_max, "margins": margins,
            "rank_spearman": rhos, "dist_df": dist_df, "events": events, "arrays": arrays, "frame_lists": frame_lists}


if __name__ == "__main__":
    res = compute_all()
    tb = res["table"]
    for g, c in res["caps"].items():
        print(f"{g:6s} tau={c.tau:.3f}s v0={c.v0:.2f}ft/s acc={c.acc:.2f}ft/s2 vmax={c.vmax:.1f}ft/s "
              f"max-effort acc={res['caps_max'][g].acc:.0f}ft/s2")
    print(tb[["arrival_time_s", "required_distance_ft", "reaction_margin_s", "difficulty"]].describe().round(3))
    print("negative margin (all / on net):", (tb.reaction_margin_s < 0).mean().round(3),
          (tb.reaction_margin_s[tb.on_net] < 0).mean().round(3))
    print("rank spearman median:", np.median(res["rank_spearman"]).round(3))
