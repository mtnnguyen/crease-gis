"""Load SPL goalie shot JSON files into tidy pandas tables.

Tables produced
---------------
shots   : one row per shot (metadata)
frames  : one row per (shot, frame) with puck position/velocity
joints  : one row per (shot, frame, joint) with x, y, z in feet

Coordinate system (from the SPL docs): origin at center ice, +x toward the
net used in the session (goal line at x = 89 ft), +y up the rink diagram,
+z above the ice. Units are feet and seconds.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "data" / "raw"

JOINTS = [
    "NOSE", "LEFT_EYE", "RIGHT_EYE", "LEFT_EAR", "RIGHT_EAR", "NECK",
    "LEFT_SHOULDER", "RIGHT_SHOULDER", "LEFT_ELBOW", "RIGHT_ELBOW",
    "LEFT_WRIST", "RIGHT_WRIST", "MID_HIP", "LEFT_HIP", "RIGHT_HIP",
    "LEFT_KNEE", "RIGHT_KNEE", "LEFT_ANKLE", "RIGHT_ANKLE",
]

GOAL_LINE_X = 89.0
POST_Y = 3.0        # NHL net is 6 ft wide
CROSSBAR_Z = 4.0    # and 4 ft tall


def shot_files(raw_dir: Path = RAW_DIR) -> list[Path]:
    return sorted(raw_dir.glob("*/*/HK_GL_*.json"))


def load_all(raw_dir: Path = RAW_DIR) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    files = shot_files(raw_dir)
    if not files:
        raise FileNotFoundError(
            f"No SPL shot files (*/*/HK_GL_*.json) in {raw_dir}. "
            "Download them with: PYTHONPATH=src python -m creasegis.fetch_data"
        )
    shot_rows, frame_rows, joint_rows = [], [], []
    for path in files:
        d = json.loads(path.read_text())
        m = d["metadata"]
        shot_id = f'{m["participant_id"]}_{m["shot_number"]}'
        shot_rows.append({
            "shot_id": shot_id,
            "session_date": m["session_date"],
            "participant_id": m["participant_id"],
            "shot_seq": int(m["shot_number"][1:]),
            "duration_s": m["duration__s"],
            "n_frames": len(d["tracking"]),
        })
        for fr in d["tracking"]:
            p = fr["data"]["puck"] or [np.nan] * 3
            v = fr["data"]["puck_velocity"] or [np.nan] * 3
            frame_rows.append({
                "shot_id": shot_id, "frame": fr["frame"], "t": fr["time"] / 1000.0,
                "puck_x": p[0], "puck_y": p[1], "puck_z": p[2],
                "puck_vx": v[0], "puck_vy": v[1], "puck_vz": v[2],
            })
            for j, xyz in fr["data"]["goalie"].items():
                xyz = xyz or [np.nan] * 3
                joint_rows.append({
                    "shot_id": shot_id, "frame": fr["frame"], "joint": j,
                    "x": xyz[0], "y": xyz[1], "z": xyz[2],
                })
    return pd.DataFrame(shot_rows), pd.DataFrame(frame_rows), pd.DataFrame(joint_rows)


def joint_array(joints: pd.DataFrame, shot_id: str) -> np.ndarray:
    """Return array of shape (n_frames, 19, 3) in JOINTS order."""
    sub = joints[joints.shot_id == shot_id]
    wide = sub.pivot_table(index="frame", columns="joint", values=["x", "y", "z"])
    arr = np.stack([np.stack([wide[(c, j)].to_numpy() for c in "xyz"], axis=-1) for j in JOINTS], axis=1)
    return arr
