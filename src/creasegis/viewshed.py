"""Exposed Net %: a viewshed of the net mouth from the puck.

GIS idea: a viewshed is the part of the landscape an observer can see when
terrain blocks the line of sight. Here

    observer = the puck at the release point
    terrain  = the goalie's padded body (capsules built from keypoints)
    target   = the net mouth, the rectangle x = 89, -3 <= y <= 3, 0 <= z <= 4

We project the body onto the goal-line plane by central projection from the
puck (like casting a shadow from a point light), union the shadows, and the
part of the net mouth left uncovered is what the shooter can see.

Conventions (shooter's view, looking toward +x): shooter's LEFT is +y and
shooter's RIGHT is -y. This matches `shooter_side` in sql/01_views.sql
(release_y < 0 -> 'right').
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
from scipy.ndimage import median_filter
from shapely.geometry import Point, box
from shapely.ops import unary_union

from .events import detect_all
from .load import CROSSBAR_Z, GOAL_LINE_X, JOINTS, POST_Y, REPO_ROOT, joint_array, load_all

J = {name: i for i, name in enumerate(JOINTS)}
NET = box(-POST_Y, 0.0, POST_Y, CROSSBAR_Z)       # net mouth in (y, z), feet
NET_AREA = NET.area                               # 24 ft^2
DERIVED = REPO_ROOT / "data" / "derived"
FIGURES = REPO_ROOT / "reports" / "figures"

# ---------------------------------------------------------------------------
# Tunable equipment assumptions (feet). These are the only "magic numbers";
# change them here and every result updates.
# ---------------------------------------------------------------------------
CFG = {
    "torso_radius": 0.75,        # chest protector ~1.5 ft wide, capsule mid-hip -> neck
    "shoulder_radius": 0.35,     # shoulder caps, capsule left -> right shoulder
    "head_radius": 0.45,         # helmet + mask, sphere at mean of nose/ears
    "upper_arm_radius": 0.30,    # padded arm, shoulder -> elbow
    "forearm_radius": 0.30,      # padded arm, elbow -> wrist
    "hand_radius": 0.60,         # blocker / glove, modelled as a sphere at each wrist
                                 # (orientation unknown, so this is the face-on upper bound)
    "thigh_radius": 0.40,        # thigh guard + top of the pad, hip -> knee
    "pad_radius": 0.45,          # leg pad half-width (~11 in pad), knee -> ankle
    "pad_to_ice": True,          # extend the pad from the ankle down to the ice
    "stick": False,              # optional stick paddle on the ice in front of the feet
    "stick_height": 0.30,        # paddle height (ft)
    "stick_forward": 1.0,        # how far in front of the ankles the paddle sits (ft)
    "five_hole_z": 1.2,          # five-hole = gap between the legs below this height
    "zone_split_z": 2.0,         # high / low split
    "glitch_tol": 0.35,          # reject a segment if its length is >35% off the shot median
}

# (name, parent joint, child joint, radius key). Order matters for cleaning:
# parents are fixed before children.
SEGMENTS = [
    ("l_thigh", "LEFT_HIP", "LEFT_KNEE", "thigh_radius"),
    ("r_thigh", "RIGHT_HIP", "RIGHT_KNEE", "thigh_radius"),
    ("l_shin", "LEFT_KNEE", "LEFT_ANKLE", "pad_radius"),
    ("r_shin", "RIGHT_KNEE", "RIGHT_ANKLE", "pad_radius"),
    ("l_upper_arm", "LEFT_SHOULDER", "LEFT_ELBOW", "upper_arm_radius"),
    ("r_upper_arm", "RIGHT_SHOULDER", "RIGHT_ELBOW", "upper_arm_radius"),
    ("l_forearm", "LEFT_ELBOW", "LEFT_WRIST", "forearm_radius"),
    ("r_forearm", "RIGHT_ELBOW", "RIGHT_WRIST", "forearm_radius"),
]


# ---------------------------------------------------------------------------
# 1. Clean keypoints
# ---------------------------------------------------------------------------
def clean_joints(arr: np.ndarray, tol: float = CFG["glitch_tol"]) -> np.ndarray:
    """Remove tracking glitches from a (n_frames, 19, 3) array.

    Step 1: 5-frame (~0.08 s) median filter in time kills single-frame spikes.
    Step 2: for each limb segment, frames whose length is more than `tol`
    off the shot's median are rejected; the child joint is rebuilt as
    parent + the offset vector from the nearest good frame.
    """
    out = median_filter(arr, size=(5, 1, 1), mode="nearest")
    for _, p, c, _ in SEGMENTS:
        vec = out[:, J[c]] - out[:, J[p]]
        length = np.linalg.norm(vec, axis=1)
        med = np.median(length)
        good = np.abs(length - med) <= tol * med
        if good.all() or not good.any():
            continue
        good_idx = np.flatnonzero(good)
        for i in np.flatnonzero(~good):
            k = good_idx[np.argmin(np.abs(good_idx - i))]
            out[i, J[c]] = out[i, J[p]] + vec[k]
    return out


# ---------------------------------------------------------------------------
# 2. Occupancy model: capsules and spheres in 3D
# ---------------------------------------------------------------------------
def body_shapes(frame_joints: np.ndarray, cfg: dict = CFG) -> list[tuple[str, np.ndarray, np.ndarray, float]]:
    """Goalie occupancy model for one frame.

    Returns a list of capsules (name, a, b, radius); a sphere is a capsule
    with a == b. Input is one (19, 3) frame of keypoints.
    """
    P = lambda n: frame_joints[J[n]]
    shapes = []
    head = np.mean([P("NOSE"), P("LEFT_EAR"), P("RIGHT_EAR")], axis=0)
    shapes.append(("head", head, head, cfg["head_radius"]))
    shapes.append(("torso", P("MID_HIP"), P("NECK"), cfg["torso_radius"]))
    shapes.append(("shoulders", P("LEFT_SHOULDER"), P("RIGHT_SHOULDER"), cfg["shoulder_radius"]))
    for name, p, c, rkey in SEGMENTS:
        shapes.append((name, P(p), P(c), cfg[rkey]))
    for side in ("LEFT", "RIGHT"):
        w = P(f"{side}_WRIST")
        shapes.append((f"{side[0].lower()}_hand", w, w, cfg["hand_radius"]))
        if cfg["pad_to_ice"]:
            ank = P(f"{side}_ANKLE")
            ice = np.array([ank[0], ank[1], 0.0])
            shapes.append((f"{side[0].lower()}_pad_low", ank, ice, cfg["pad_radius"]))
    if cfg["stick"]:
        # paddle: thin capsule lying on the ice between the feet, a bit in front
        h = cfg["stick_height"] / 2
        la, ra = P("LEFT_ANKLE").copy(), P("RIGHT_ANKLE").copy()
        for a in (la, ra):
            a[0] -= cfg["stick_forward"]
            a[2] = h
        shapes.append(("stick", la, ra, h))
    return shapes


# ---------------------------------------------------------------------------
# 3. Central projection onto the goal-line plane
# ---------------------------------------------------------------------------
def _project_point(p: np.ndarray, eye: np.ndarray) -> tuple[np.ndarray, float]:
    """Project p onto x = GOAL_LINE_X along the ray from eye. Returns ((y, z), scale)."""
    scale = (GOAL_LINE_X - eye[0]) / (p[0] - eye[0])   # distance ratio
    q = eye + scale * (p - eye)
    return q[1:], scale


def project_to_net(shapes, eye_point: np.ndarray):
    """Shadow of the body on the goal-line plane, as one shapely geometry in (y, z).

    Each capsule end projects to a circle whose radius is scaled by the
    distance ratio; the capsule's shadow is the convex hull of its two end
    circles. Parts of the body that are not in front of the eye are skipped.
    """
    polys = []
    for _, a, b, r in shapes:
        if min(a[0], b[0]) - r <= eye_point[0] + 0.5:
            continue   # body part at or behind the puck: cannot block
        qa, sa = _project_point(a, eye_point)
        qb, sb = _project_point(b, eye_point)
        ca, cb = Point(qa).buffer(r * sa, 16), Point(qb).buffer(r * sb, 16)
        polys.append(ca if np.allclose(a, b) else ca.union(cb).convex_hull)
    return unary_union(polys)


# ---------------------------------------------------------------------------
# 4. Exposure and zones
# ---------------------------------------------------------------------------
def zone_polygons(shapes, eye_point: np.ndarray, cfg: dict = CFG) -> dict:
    """Net-mouth zones from the shooter's view (left = +y, right = -y).

    The five-hole is the strip between the projected leg-pad centre lines,
    from the ice up to `five_hole_z`.
    """
    zs = cfg["zone_split_z"]
    zones = {
        "high_left": box(0, zs, POST_Y, CROSSBAR_Z),
        "high_right": box(-POST_Y, zs, 0, CROSSBAR_Z),
        "low_left": box(0, 0, POST_Y, zs),
        "low_right": box(-POST_Y, 0, 0, zs),
    }
    legs = {name: (a, b) for name, a, b, _ in shapes if name in ("l_shin", "r_shin")}
    ys = [np.mean([_project_point(p, eye_point)[0][0] for p in legs[k]]) for k in ("l_shin", "r_shin")]
    lo, hi = min(ys), max(ys)
    zones["five_hole"] = box(lo, 0, hi, cfg["five_hole_z"]).intersection(NET) if hi - lo > 1e-6 else box(0, 0, 0, 0)
    return zones


def exposure(frame_joints: np.ndarray, eye_point: np.ndarray, target_yz=None, cfg: dict = CFG) -> dict:
    """Exposed net % (overall and by zone) for one goalie frame seen from eye_point."""
    shapes = body_shapes(frame_joints, cfg)
    shadow = project_to_net(shapes, eye_point)
    open_area = NET.difference(shadow)
    out = {"exposed_net_pct": 100 * open_area.area / NET_AREA}
    for zname, zpoly in zone_polygons(shapes, eye_point, cfg).items():
        a = zpoly.area
        out[f"exp_{zname}"] = 100 * open_area.intersection(zpoly).area / a if a > 1e-6 else 0.0
        if zname == "five_hole":
            out["five_hole_open_ft2"] = open_area.intersection(zpoly).area
    if target_yz is not None:
        pt = Point(target_yz)
        out["target_exposed"] = bool(NET.covers(pt) and not shadow.contains(pt))
    return out


# ---------------------------------------------------------------------------
# 5. Batch over all shots
# ---------------------------------------------------------------------------
def _shot_context(events: pd.DataFrame) -> pd.DataFrame:
    """Shot angle / side / distance, same formulas as release_snapshot."""
    e = events.copy()
    e["shot_distance_ft"] = np.hypot(GOAL_LINE_X - e.release_x, e.release_y)
    e["shot_angle_deg"] = np.degrees(np.arctan2(e.release_y.abs(), GOAL_LINE_X - e.release_x))
    e["shooter_side"] = np.where(e.release_y < 0, "right", "left")
    return e


def compute_all(frames: pd.DataFrame, joints: pd.DataFrame, events: pd.DataFrame | None = None,
                cfg: dict = CFG) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Viewshed for every detected shot.

    Returns (release, timeseries):
    - release: one row per shot at the release frame
    - timeseries: one row per frame from release to the frame the puck
      reaches the goal line, always viewed from the release point so the
      only thing changing is the goalie.
    """
    if events is None:
        events = detect_all(frames)
    events = _shot_context(events)
    rel_rows, ts_rows = [], []
    for e in events.itertuples(index=False):
        arr = clean_joints(joint_array(joints, e.shot_id), cfg["glitch_tol"])
        fnums = np.sort(frames.loc[frames.shot_id == e.shot_id, "frame"].unique())
        times = frames[frames.shot_id == e.shot_id].set_index("frame").t.reindex(fnums).to_numpy()
        eye = np.array([e.release_x, e.release_y, max(e.release_z, 0.1)])
        target = (e.goal_y, e.goal_z)
        i0 = int(np.searchsorted(fnums, e.release_frame))
        i1 = min(int(np.searchsorted(times, e.goal_t)), len(fnums) - 1)
        for i in range(i0, max(i1, i0) + 1):
            res = exposure(arr[i], eye, target, cfg)
            res["target_exposed"] = bool(res["target_exposed"] and e.on_net)
            ts_rows.append({"shot_id": e.shot_id, "frame": int(fnums[i]),
                            "t_since_release": float(times[i] - e.release_t), **res})
            if i == i0:
                rel_rows.append({"shot_id": e.shot_id, "release_frame": int(e.release_frame), **res, "on_net": e.on_net,
                                 "goal_y": e.goal_y, "goal_z": e.goal_z,
                                 "release_x": e.release_x, "release_y": e.release_y,
                                 "release_z": e.release_z, "shot_distance_ft": e.shot_distance_ft,
                                 "shot_angle_deg": e.shot_angle_deg, "shooter_side": e.shooter_side,
                                 "goalie_x": arr[i, J["MID_HIP"], 0], "goalie_y": arr[i, J["MID_HIP"], 1]})
    release = pd.DataFrame(rel_rows)
    ts = pd.DataFrame(ts_rows)
    # how much he closed (or opened) between release and arrival
    last = ts.groupby("shot_id").exposed_net_pct.last().rename("exposed_at_arrival_pct")
    release = release.merge(last, on="shot_id")
    # coach framing: near side = the side the shooter is on ("short side")
    left = release.shooter_side == "left"
    for h in ("high", "low"):
        release[f"exp_near_{h}"] = np.where(left, release[f"exp_{h}_left"], release[f"exp_{h}_right"])
        release[f"exp_far_{h}"] = np.where(left, release[f"exp_{h}_right"], release[f"exp_{h}_left"])
    release["exposure_change_pct"] = release.exposed_at_arrival_pct - release.exposed_net_pct
    return release, ts


def main() -> None:
    t0 = time.time()
    _, frames, joints = load_all()
    release, ts = compute_all(frames, joints)
    DERIVED.mkdir(parents=True, exist_ok=True)
    release.to_csv(DERIVED / "viewshed_release.csv", index=False)
    ts.to_csv(DERIVED / "viewshed_timeseries.csv", index=False)
    print(f"{len(release)} shots, {len(ts)} frames in {time.time() - t0:.1f}s")
    print(release[["exposed_net_pct", "exp_high_left", "exp_high_right", "exp_low_left",
                   "exp_low_right", "exp_five_hole"]].describe().round(1))


if __name__ == "__main__":
    main()
