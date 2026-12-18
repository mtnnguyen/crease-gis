"""Detect key moments in each shot sequence from puck tracking.

Every sequence in the 2026-08-06 session is a corner-pass-then-shot drill:
the puck starts below the goal line, is passed out to a shooter in the slot,
and is then shot at the net. We detect:

- reception : frame where the puck is farthest from the net (min x), i.e. the
              shooter's stick
- release   : first frame after reception where the puck is clearly travelling
              toward the net (vx > VX_MIN and speed > SPEED_MIN)
- the shot line : a straight-line fit through detected puck positions in the
              first FIT_WINDOW_S seconds after release. Puck tracking is missing
              ~35% of the time (occlusion), so we model the shot as a line in
              3D rather than relying on frames near the goalie, where the puck is
              most often hidden.
- arrival   : time the fitted line reaches the goalie's plane (his MID_HIP x at
              release) and the goal line (x = 89).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

from .load import GOAL_LINE_X, POST_Y, CROSSBAR_Z

VX_MIN = 20.0       # ft/s toward the net
SPEED_MIN = 35.0    # ft/s
FIT_WINDOW_S = 0.20
SKIP_S = 1 / 30


@dataclass
class ShotEvents:
    shot_id: str
    reception_frame: int
    release_frame: int
    release_t: float
    release_x: float
    release_y: float
    release_z: float
    speed_fps: float          # speed along fitted line
    dir_x: float
    dir_y: float
    dir_z: float
    goal_t: float             # time the line reaches the goal line
    goal_y: float             # where the line crosses the goal line
    goal_z: float
    on_net: bool              # line passes inside the posts and under the bar
    n_fit_points: int


def _fit_line(t: np.ndarray, xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Least-squares fit xyz(t) = p0 + v * t. Returns (p0, v)."""
    A = np.vstack([np.ones_like(t), t]).T
    coef, *_ = np.linalg.lstsq(A, xyz, rcond=None)
    return coef[0], coef[1]


def detect(frames: pd.DataFrame, shot_id: str) -> ShotEvents | None:
    f = frames[frames.shot_id == shot_id].sort_values("frame").reset_index(drop=True)
    speed = np.sqrt(f.puck_vx**2 + f.puck_vy**2 + f.puck_vz**2)
    if f.puck_x.notna().sum() < 5:
        return None
    # The shot is the strongest push toward the net; the reception is the
    # farthest-out puck position before it (later minima are rebounds).
    peak = int(f.puck_vx.idxmax())
    rec = int(f.puck_x[: peak + 1].idxmin())
    cand = f.index[(f.index > rec) & (f.index <= peak) & (f.puck_vx > VX_MIN) & (speed > SPEED_MIN)]
    if len(cand) == 0:
        return None
    rel = int(cand[0])
    t0 = f.t[rel]
    # Skip the first SKIP_S after release (stick contact, acceleration), then
    # fit only while the puck is still well in front of the goalie.
    win = f[(f.t >= t0 + SKIP_S) & (f.t <= t0 + SKIP_S + FIT_WINDOW_S)
            & f.puck_x.notna() & (f.puck_x < GOAL_LINE_X - 6)]
    if len(win) < 3:
        return None
    p0, v = _fit_line(win.t.to_numpy() - t0, win[["puck_x", "puck_y", "puck_z"]].to_numpy())
    if v[0] <= 0:
        return None
    tg = (GOAL_LINE_X - p0[0]) / v[0]
    gy, gz = p0[1] + v[1] * tg, max(p0[2] + v[2] * tg, 0.0)
    sp = float(np.linalg.norm(v))
    return ShotEvents(
        shot_id=shot_id, reception_frame=int(f.frame[rec]), release_frame=int(f.frame[rel]),
        release_t=float(t0), release_x=float(p0[0]), release_y=float(p0[1]), release_z=float(p0[2]),
        speed_fps=sp, dir_x=float(v[0] / sp), dir_y=float(v[1] / sp), dir_z=float(v[2] / sp),
        goal_t=float(t0 + tg), goal_y=float(gy), goal_z=float(gz),
        on_net=bool(abs(gy) <= POST_Y and gz <= CROSSBAR_Z), n_fit_points=len(win),
    )


def detect_all(frames: pd.DataFrame) -> pd.DataFrame:
    rows = [detect(frames, s) for s in frames.shot_id.unique()]
    return pd.DataFrame([asdict(r) for r in rows if r is not None])
