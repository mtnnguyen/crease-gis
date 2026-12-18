"""Beat the Pass: was he set on the shooter's angle before the puck left the stick?

Every rep is the same play: the puck starts in the corner below the goal line,
goes out to a shooter in the slot, and is shot. Timeline per rep:

pass start   first frame the puck moves faster than PASS_SPEED. The clips are
             trimmed to the pass, so this is frame 0 or 1 in 61 of 73 reps.
reception    puck reaches the shooter (from events.py)
release      puck leaves the stick (from events.py)
set moment   start of the final unbroken run of frames, ending at release, in
             which his hips are slower than SET_SPEED (the readiness.py rule)
             and he is within ANGLE_TOL degrees of the line from the puck to
             the net centre (angle measured at the puck, puck position
             interpolated through tracking gaps).

Beat-the-Pass margin (s) = release time - set moment. If he is not set at
release, the margin is negative: minus the time after release until he first
meets the set rule (angle judged from the release point), capped at the time
the puck reaches him.

Also: pass travel time, hold time (reception to release), the angle change the
pass forces (bearing from net centre, corner vs release point), his hip path
from pass to release against the straight line (movement efficiency), and the
number of pushes (hip-speed peaks above SET_SPEED).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.signal import find_peaks

from .load import GOAL_LINE_X
from .positioning import J
from .readiness import SET_SPEED

PASS_SPEED = 10.0      # ft/s, puck counts as passed once faster than this
ANGLE_TOL = 1.0        # deg at the puck; past 1 deg the angle part of the gap jumps (positioning.md)
ONE_TIMER_S = 0.10     # released within 0.1 s of the catch
PUSH_PROMINENCE = 1.0  # ft/s, a push must stand out this much from the dips around it
MIN_MOVE_FT = 0.5      # below this straight-line move, efficiency is not defined
NET_CENTRE = np.array([GOAL_LINE_X, 0.0])


def bearing_deg(x, y):
    """Bearing of a point seen from net centre (0 = straight out, sign = side)."""
    return np.degrees(np.arctan2(y, GOAL_LINE_X - np.asarray(x)))


def puck_path(f: pd.DataFrame) -> pd.DataFrame:
    """Puck x, y per frame with tracking gaps filled by linear interpolation."""
    p = f.set_index("frame")[["t", "puck_x", "puck_y", "puck_vx", "puck_vy"]].copy()
    p[["px", "py"]] = p[["puck_x", "puck_y"]].interpolate(limit_area="inside").bfill().ffill()
    return p


def angle_off(hip_xy: np.ndarray, puck_xy: np.ndarray) -> np.ndarray:
    """Angle (deg, at the puck) between the puck-to-net-centre line and the puck-to-hips line.

    Both inputs are (n, 2). This is how far off his angle is as the shooter sees it.
    """
    to_net = NET_CENTRE - puck_xy
    to_hip = hip_xy - puck_xy
    cross = to_net[:, 0] * to_hip[:, 1] - to_net[:, 1] * to_hip[:, 0]
    dot = (to_net * to_hip).sum(axis=1)
    return np.degrees(np.abs(np.arctan2(cross, dot)))


def set_flags(track: pd.DataFrame, puck: pd.DataFrame, speed_tol: float, angle_tol: float,
              freeze_after: int | None = None) -> pd.Series:
    """True on frames where he is set (slow hips and on angle).

    After ``freeze_after`` (the release frame) the angle is judged from the
    release point, because the puck is on its way to the net.
    """
    p = puck.reindex(track.index)[["px", "py"]].to_numpy().copy()
    if freeze_after is not None:
        after = track.index > freeze_after
        p[after] = puck.loc[freeze_after, ["px", "py"]].to_numpy(dtype=float)
    ang = angle_off(track[["MID_HIP_x", "MID_HIP_y"]].to_numpy(), p)
    speed = track.hip_speed.ffill().to_numpy()
    return pd.Series((speed < speed_tol) & (ang < angle_tol), index=track.index)


def btp_margin(track, puck, release_frame, arrival_s, speed_tol=SET_SPEED, angle_tol=ANGLE_TOL):
    """(margin_s, set_t). set_t is NaN when he was not set at release."""
    ok = set_flags(track, puck, speed_tol, angle_tol, freeze_after=release_frame)
    t = track.t
    t_rel = t[release_frame]
    if ok[release_frame]:
        pre = ok.loc[:release_frame]
        broken = pre.index[~pre.to_numpy()]
        first = pre.index[0] if len(broken) == 0 else pre.index[pre.index > broken[-1]][0]
        return float(t_rel - t[first]), float(t[first])
    post = ok.loc[release_frame:]
    hit = post.index[post.to_numpy() & (t.loc[post.index] - t_rel <= arrival_s).to_numpy()]
    late = float(t[hit[0]] - t_rel) if len(hit) else arrival_s
    return -late, np.nan


def movement(track: pd.DataFrame, start: int, end: int, speed_tol: float = SET_SPEED) -> dict:
    """Hip path, straight-line move, efficiency and push count between two frames."""
    seg = track.loc[start:end]
    xy = seg[["MID_HIP_x", "MID_HIP_y"]].interpolate(limit_direction="both").to_numpy()
    path = float(np.linalg.norm(np.diff(xy, axis=0), axis=1).sum())
    straight = float(np.linalg.norm(xy[-1] - xy[0]))
    speed = seg.hip_speed.interpolate(limit_direction="both").to_numpy()
    peaks, _ = find_peaks(speed, height=speed_tol, prominence=PUSH_PROMINENCE, distance=6)
    moving = np.flatnonzero(speed >= speed_tol)
    return {
        "hip_path_ft": path,
        "hip_straight_ft": straight,
        "move_efficiency": straight / path if straight >= MIN_MOVE_FT and path > 0 else np.nan,
        "n_pushes": int(len(peaks)),
        "peak_hip_speed_fps": float(np.nanmax(speed)),
        "first_push_s": float(seg.t.iloc[moving[0]] - seg.t.iloc[0]) if len(moving) else np.nan,
    }


def move_pattern(n_pushes: int) -> str:
    return {0: "no push", 1: "one push"}.get(n_pushes, "multiple pushes")


def shot_timing(frames: pd.DataFrame, events: pd.DataFrame, tracks: dict, arrival: pd.Series,
                speed_tol: float = SET_SPEED, angle_tol: float = ANGLE_TOL) -> pd.DataFrame:
    """One row per detected shot with the Beat-the-Pass timeline and movement measures.

    ``arrival`` maps shot_id to the puck's travel time from release to his plane.
    """
    rows = []
    for e in events.itertuples(index=False):
        puck = puck_path(frames[frames.shot_id == e.shot_id])
        tr = tracks[e.shot_id]
        speed = np.hypot(puck.puck_vx, puck.puck_vy)
        moving = puck.index[(speed > PASS_SPEED).to_numpy()]
        pass_f = int(moving[0]) if len(moving) else int(puck.index[0])
        t = puck.t
        margin, set_t = btp_margin(tr, puck, e.release_frame, float(arrival[e.shot_id]), speed_tol, angle_tol)
        start_xy = puck.loc[pass_f, ["px", "py"]].to_numpy(dtype=float)
        rel_xy = puck.loc[e.release_frame, ["px", "py"]].to_numpy(dtype=float)
        hip_rel = tr.loc[e.release_frame, ["MID_HIP_x", "MID_HIP_y"]].to_numpy(dtype=float)
        rows.append({
            "shot_id": e.shot_id,
            "pass_frame": pass_f,
            "pass_t_s": float(t[pass_f]),
            "pass_time_s": float(t[e.reception_frame] - t[pass_f]),
            "hold_time_s": float(t[e.release_frame] - t[e.reception_frame]),
            "pass_angle_change_deg": float(abs(bearing_deg(*rel_xy) - bearing_deg(*start_xy))),
            "pass_lateral_ft": float(abs(rel_xy[1] - start_xy[1])),
            "set_t_s": set_t,
            "set_before_reception": bool(set_t <= t[e.reception_frame]) if not np.isnan(set_t) else False,
            "btp_margin_s": margin,
            "set_at_release": margin > 0,
            "angle_off_release_deg": float(angle_off(hip_rel[None], rel_xy[None])[0]),
            **movement(tr, pass_f, e.release_frame, speed_tol),
        })
    out = pd.DataFrame(rows)
    out["one_timer"] = out.hold_time_s <= ONE_TIMER_S
    out["move_pattern"] = out.n_pushes.map(move_pattern)
    return out


def required_move_ft(events: pd.DataFrame, poses: pd.DataFrame) -> pd.Series:
    """Distance from his hips to where the shot is going, both seen along the shot line.

    The crossing point on the goal line is clipped to the net mouth, so a shot
    that misses counts as aimed at the nearest part of the net. With a parallel
    projection along the shot this offset is the same in any plane, so it
    matches reachability's puck_offset_ft for on-net shots.
    """
    pose = poses.set_index("shot_id").pose
    out = {}
    for e in events.itertuples(index=False):
        hip = pose[e.shot_id][J["MID_HIP"]]
        d = np.array([e.dir_x, e.dir_y, e.dir_z])
        s = (GOAL_LINE_X - hip[0]) / d[0]
        hip_g = hip[1:] + s * d[1:]
        cross = np.array([np.clip(e.goal_y, -3, 3), np.clip(e.goal_z, 0, 4)])
        out[e.shot_id] = float(np.linalg.norm(cross - hip_g))
    return pd.Series(out)


def pct_rank(s: pd.Series) -> pd.Series:
    """Percentile rank 0-100 within the session (average rank for ties)."""
    return 100 * (s.rank(method="average") - 1) / (len(s) - 1)


def shot_threat(arrival_s: pd.Series, move_ft: pd.Series, angle_change: pd.Series) -> pd.Series:
    """Shot Threat 0-100: percentile of the mean of three session percentiles.

    Less time (arrival), more required movement and a bigger pass-induced angle
    change all raise the threat. 50 = a typical shot in this session.
    """
    mean_pct = (pct_rank(-arrival_s) + pct_rank(move_ft) + pct_rank(angle_change)) / 3
    return pct_rank(mean_pct)
