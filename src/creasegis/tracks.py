"""Clean, smoothed goalie tracks shared by readiness.py and fatigue.py.

Glitch frames (from quality.clean_mask) are blanked, short gaps are filled by
linear interpolation, and positions are smoothed with a Savitzky-Golay filter
(local quadratic fit), which also gives clean velocities by differentiating
the fitted polynomial instead of raw frame-to-frame differences.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.signal import savgol_filter

from .quality import FPS, wide_joints

SG_WINDOW = 9      # frames (0.15 s at 60 fps)
SG_ORDER = 2
MAX_GAP = 12       # frames we are willing to interpolate across (0.2 s)

TRACK_JOINTS = ["MID_HIP", "LEFT_HIP", "RIGHT_HIP", "LEFT_SHOULDER", "RIGHT_SHOULDER",
                "LEFT_ANKLE", "RIGHT_ANKLE", "LEFT_KNEE", "RIGHT_KNEE", "NECK"]


def masked_wide(joints: pd.DataFrame, mask: pd.DataFrame) -> pd.DataFrame:
    """Wide joint table with glitch coordinates set to NaN."""
    j = joints.merge(mask, on=["shot_id", "frame", "joint"])
    j.loc[~j.ok, ["x", "y", "z"]] = np.nan
    return wide_joints(j.drop(columns="ok"))


def smooth_shot(w_shot: pd.DataFrame) -> pd.DataFrame:
    """Interpolate gaps and Savitzky-Golay smooth every column of one shot.

    Adds velocity columns ``<col>_v`` (ft/s). A column stays NaN where the gap
    was longer than MAX_GAP frames.
    """
    out = {}
    for col in w_shot.columns:
        s = w_shot[col].interpolate(limit=MAX_GAP, limit_area="inside").bfill(limit=MAX_GAP).ffill(limit=MAX_GAP)
        arr = s.to_numpy()
        ok = ~np.isnan(arr)
        sm = np.full_like(arr, np.nan)
        vel = np.full_like(arr, np.nan)
        if ok.sum() > SG_WINDOW:
            filled = np.where(ok, arr, np.interp(np.arange(len(arr)), np.flatnonzero(ok), arr[ok]))
            sm = savgol_filter(filled, SG_WINDOW, SG_ORDER)
            vel = savgol_filter(filled, SG_WINDOW, SG_ORDER, deriv=1, delta=1 / FPS)
            sm[~ok], vel[~ok] = np.nan, np.nan
        out[col] = sm
        out[f"{col}_v"] = vel
    return pd.DataFrame(out, index=w_shot.index)


def goalie_tracks(joints: pd.DataFrame, mask: pd.DataFrame, frames: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Dict shot_id -> smoothed track (indexed by frame) with time column ``t``
    and hip planar speed ``hip_speed`` (ft/s)."""
    keep = joints[joints.joint.isin(TRACK_JOINTS)]
    w = masked_wide(keep, mask[mask.joint.isin(TRACK_JOINTS)])
    tracks = {}
    for sid, g in w.groupby(level="shot_id"):
        tr = smooth_shot(g.droplevel("shot_id"))
        tr["t"] = frames[frames.shot_id == sid].set_index("frame").t.reindex(tr.index)
        tr["hip_speed"] = np.hypot(tr.MID_HIP_x_v, tr.MID_HIP_y_v)
        tracks[sid] = tr
    return tracks
