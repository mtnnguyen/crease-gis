"""Positioning Gap: how much net he gives away by where he stands at release.

For each shot we take the goalie's exact body shape at release and build an
"ideal self" ghost from it: the same pose slid onto the puck-to-net-centre
line (angle) and moved to his ideal depth for that shot (depth). Body size,
stance and the way he faces stay fixed, so

    Positioning Gap = actual exposed net % - ghost exposed net %

is net given away by position alone. The gap is split into angle and depth
parts with Shapley averaging over the orders in which the fixes can be
applied, so the parts always add up to the total.

Squareness is reported separately in degrees (square_off_deg). Rotating the
whole skeleton to face the puck is not a good model of how a goalie squares
up (he turns his shoulders and pads, not a rigid body), and in testing it
made the ghost expose more net on average, so it is left out of the gap.

Depth is measured along the puck-to-net-centre line, from the centre of the
goal line to his MID_HIP. The ideal depth rules are described in DEPTH_RULES.
The pipeline that runs this for every shot is coach_report.py.
"""
from __future__ import annotations

from itertools import combinations
from math import factorial

import numpy as np
import pandas as pd
from shapely.geometry import box

from .load import CROSSBAR_Z, GOAL_LINE_X, JOINTS, POST_Y, joint_array
from .readiness import facing_vector
from .viewshed import CFG, NET, NET_AREA, body_shapes, clean_joints, project_to_net

J = {n: i for i, n in enumerate(JOINTS)}
NET_CENTRE = np.array([GOAL_LINE_X, 0.0])
NET_IN2 = 72 * 48            # 6 ft x 4 ft net mouth in square inches
CREASE_R = 6.0               # crease radius (ft)
FIXES = ("angle", "depth")
DEPTH_RULES = {
    "own_norm": "his own typical depth for a shot from that distance and angle (OLS fit on the session)",
    "crease_top": "as deep as he can go with both skates still inside the crease (most aggressive)",
    "none": "keep his actual depth (only the angle is corrected)",
}


def exposed_pct(pose: np.ndarray, eye: np.ndarray, cfg: dict = CFG) -> float:
    """Exposed net % for one pose seen from eye (same model as viewshed.exposure)."""
    shadow = project_to_net(body_shapes(pose, cfg), eye)
    return 100 * NET.difference(shadow).area / NET_AREA


def line_axes(puck_xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Unit vector u from net centre toward the puck, and its left normal n."""
    u = (puck_xy - NET_CENTRE) / np.linalg.norm(puck_xy - NET_CENTRE)
    return u, np.array([-u[1], u[0]])


def signed_angle(a: np.ndarray, b: np.ndarray) -> float:
    """Signed angle (deg) that rotates 2D vector a onto b (counter-clockwise +)."""
    return float(np.degrees(np.arctan2(a[0] * b[1] - a[1] * b[0], a @ b)))


def position_terms(pose: np.ndarray, puck_xy: np.ndarray, facing: np.ndarray) -> dict:
    """Where he is relative to the puck line: depth along it, offset from it, squareness."""
    hip = pose[J["MID_HIP"], :2]
    u, n = line_axes(puck_xy)
    rel = hip - NET_CENTRE
    off = rel @ n
    to_puck = puck_xy - hip
    toward_short = np.sign(n[1]) * np.sign(puck_xy[1])   # +1 if n points to the shooter's post
    return {
        "depth_line_ft": float(rel @ u),
        "angle_offset_short_ft": float(off * toward_short),
        "angle_off_deg": float(np.degrees(np.arctan2(abs(off), np.linalg.norm(to_puck)))),
        "square_off_deg": signed_angle(facing, to_puck),
    }


def place(pose: np.ndarray, puck_xy: np.ndarray, facing: np.ndarray, fixes, ideal_depth: float) -> np.ndarray:
    """Copy of pose with the chosen fixes applied (rigid move about MID_HIP)."""
    hip = pose[J["MID_HIP"], :2]
    u, n = line_axes(puck_xy)
    along, off = (hip - NET_CENTRE) @ u, (hip - NET_CENTRE) @ n
    if "depth" in fixes:
        along = ideal_depth
    if "angle" in fixes:
        off = 0.0
    new_hip = NET_CENTRE + along * u + off * n
    rot = np.radians(signed_angle(facing, puck_xy - new_hip)) if "square" in fixes else 0.0
    R = np.array([[np.cos(rot), -np.sin(rot)], [np.sin(rot), np.cos(rot)]])
    out = pose.copy()
    out[:, :2] = new_hip + (pose[:, :2] - hip) @ R.T
    return out


def crease_top_depth(pose: np.ndarray, puck_xy: np.ndarray, facing: np.ndarray) -> float:
    """Deepest along-line hip depth with both ankles inside the crease (on angle)."""
    best = 0.5
    for d in np.arange(0.5, CREASE_R + 0.01, 0.05):
        g = place(pose, puck_xy, facing, FIXES, d)
        ank = g[[J["LEFT_ANKLE"], J["RIGHT_ANKLE"]], :2] - NET_CENTRE
        if np.linalg.norm(ank, axis=1).max() > CREASE_R:
            break
        best = d
    return float(best)


def shapley(values: dict) -> dict:
    """Shapley share of each fix. values maps frozenset(fixes) -> exposure reduction."""
    n = len(FIXES)
    out = {}
    for f in FIXES:
        others = [x for x in FIXES if x != f]
        total = 0.0
        for k in range(n):
            for S in combinations(others, k):
                w = factorial(k) * factorial(n - k - 1) / factorial(n)
                total += w * (values[frozenset(S) | {f}] - values[frozenset(S)])
        out[f] = total
    return out


def decompose(pose, eye, puck_xy, facing, ideal_depth, cfg: dict = CFG) -> dict:
    """Actual and ghost exposure, the gap, its Shapley parts and each fix applied alone."""
    exp = {}
    for k in range(len(FIXES) + 1):
        for S in combinations(FIXES, k):
            exp[frozenset(S)] = exposed_pct(place(pose, puck_xy, facing, S, ideal_depth), eye, cfg)
    actual, ghost = exp[frozenset()], exp[frozenset(FIXES)]
    parts = shapley({S: actual - v for S, v in exp.items()})
    out = {"exposed_actual_pct": actual, "exposed_ideal_pct": ghost, "gap_pct": actual - ghost}
    for f in FIXES:
        out[f"gap_{f}_pct"] = parts[f]
        out[f"gap_{f}_alone_pct"] = actual - exp[frozenset([f])]
    return out


def net_quadrants(shooter_y: float, split_z: float = CFG["zone_split_z"]) -> dict:
    """Four net quadrants from the shooter's view: near (his side) / far, low / high."""
    near = box(0, 0, POST_Y, CROSSBAR_Z) if shooter_y > 0 else box(-POST_Y, 0, 0, CROSSBAR_Z)
    far = box(-POST_Y, 0, 0, CROSSBAR_Z) if shooter_y > 0 else box(0, 0, POST_Y, CROSSBAR_Z)
    low, high = box(-POST_Y, 0, POST_Y, split_z), box(-POST_Y, split_z, POST_Y, CROSSBAR_Z)
    return {"near_low": near & low, "near_high": near & high, "far_low": far & low, "far_high": far & high}


def quadrant_gap_in2(pose, ghost, eye, cfg: dict = CFG) -> dict:
    """Open net (in2) he leaves beyond the ghost, per quadrant. The four add up to gap_in2."""
    open_a = NET.difference(project_to_net(body_shapes(pose, cfg), eye))
    open_g = NET.difference(project_to_net(body_shapes(ghost, cfg), eye))
    return {f"gap_{k}_in2": 144 * (open_a.intersection(q).area - open_g.intersection(q).area)
            for k, q in net_quadrants(eye[1]).items()}


def release_inputs(joints: pd.DataFrame, frames: pd.DataFrame, events: pd.DataFrame, tracks: dict,
                   cfg: dict = CFG) -> pd.DataFrame:
    """Release pose (cleaned exactly as in viewshed.py), eye point and shoulder facing per shot.

    Facing is the shoulder-line normal from the smoothed tracks, averaged over
    the 3 frames ending at release (shoulders are among the glitchiest joints).
    """
    rows = []
    for e in events.itertuples(index=False):
        arr = clean_joints(joint_array(joints, e.shot_id), cfg["glitch_tol"])
        fnums = np.sort(frames.loc[frames.shot_id == e.shot_id, "frame"].unique())
        pose = arr[int(np.searchsorted(fnums, e.release_frame))]
        win = tracks[e.shot_id].loc[e.release_frame - 2:e.release_frame]
        face = np.mean([facing_vector(r, "SHOULDER") for _, r in win.iterrows()], axis=0)
        rows.append({"shot_id": e.shot_id, "pose": pose, "facing": face / np.linalg.norm(face),
                     "eye": np.array([e.release_x, e.release_y, max(e.release_z, 0.1)]),
                     "puck_xy": np.array([e.release_x, e.release_y])})
    return pd.DataFrame(rows)


def own_norm_depth(terms: pd.DataFrame) -> pd.Series:
    """His typical along-line depth for a shot's distance and angle (OLS on the session)."""
    X = np.column_stack([np.ones(len(terms)), terms.shot_distance_ft, terms.shot_angle_deg])
    beta, *_ = np.linalg.lstsq(X, terms.depth_line_ft.to_numpy(), rcond=None)
    return pd.Series(X @ beta, index=terms.index)


def ideal_depths(inp: pd.DataFrame, terms: pd.DataFrame, rule: str) -> pd.Series:
    if rule == "own_norm":
        return own_norm_depth(terms)
    if rule == "crease_top":
        return pd.Series([crease_top_depth(r.pose, r.puck_xy, r.facing) for r in inp.itertuples()],
                         index=inp.index)
    return terms.depth_line_ft


def compute_gap(inp: pd.DataFrame, shot_ctx: pd.DataFrame, rule: str = "own_norm",
                cfg: dict = CFG, quadrants: bool = False) -> pd.DataFrame:
    """Positioning terms, ideal depth and gap decomposition for every shot.

    shot_ctx needs shot_id, shot_distance_ft and shot_angle_deg.
    """
    terms = pd.DataFrame([position_terms(r.pose, r.puck_xy, r.facing) for r in inp.itertuples()])
    terms.insert(0, "shot_id", inp.shot_id.to_numpy())
    terms = terms.merge(shot_ctx[["shot_id", "shot_distance_ft", "shot_angle_deg"]], on="shot_id")
    terms["ideal_depth_ft"] = ideal_depths(inp, terms, rule).to_numpy()
    terms["depth_error_ft"] = terms.depth_line_ft - terms.ideal_depth_ft
    dec = []
    for r, d in zip(inp.itertuples(), terms.ideal_depth_ft):
        row = decompose(r.pose, r.eye, r.puck_xy, r.facing, d, cfg)
        if quadrants:
            row |= quadrant_gap_in2(r.pose, place(r.pose, r.puck_xy, r.facing, FIXES, d), r.eye, cfg)
        dec.append(row)
    out = pd.concat([terms, pd.DataFrame(dec)], axis=1)
    out["gap_in2"] = out.gap_pct / 100 * NET_IN2
    return out.drop(columns=["shot_distance_ft", "shot_angle_deg"])
