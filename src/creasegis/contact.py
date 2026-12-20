"""Where and when the shot first hit something: the goalie, his stick or the frame.

The replay samples the puck at 30 Hz. A shot moves 2 to 3 ft between those
samples, so drawing straight lines between them cuts the corner at a save: the
puck turns a foot or more before it reaches the goalie. Here we use the full
60 Hz puck track to find the deflection and rebuild the contact point:

- slide along the tracked puck positions after the release and look for the
  first place where the path turns by more than TURN_DEG, or the puck loses more
  than 40% of its speed;
- fit one straight line to the 5 positions before the turn and one to the 4
  after it, picking the split that fits both lines best;
- the contact point is where the two lines come closest, at that time.

The turn has to happen near the goalie's skeleton (NEAR_BODY_FT, which leaves
room for pads, glove and stick) or near the posts and crossbar, so tracking
noise in open ice is not mistaken for a save. Shots where the puck is hidden
around the goalie (about a third of them) get no contact point.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .load import CROSSBAR_Z, GOAL_LINE_X, POST_Y

TURN_DEG = 25.0
SPEED_KEEP = 0.6        # outgoing speed below 60% of incoming also counts as a hit
MIN_SPEED = 25.0        # ft/s: only look while the shot is still travelling
NEAR_BODY_FT = 3.0      # from the skeleton's bones
NEAR_FRAME_FT = 1.0     # from a post or the crossbar
MAX_SPAN_S = 0.30       # skip windows with too many hidden frames
N_IN, N_OUT = 5, 4

# skeleton bones used for the distance check (indices into load.JOINTS)
BONES = [(0, 5), (5, 6), (5, 7), (6, 8), (8, 10), (7, 9), (9, 11), (5, 12), (12, 13), (12, 14),
         (13, 15), (15, 17), (14, 16), (16, 18)]
FRAME = [((GOAL_LINE_X, POST_Y, 0), (GOAL_LINE_X, POST_Y, CROSSBAR_Z)),
         ((GOAL_LINE_X, -POST_Y, 0), (GOAL_LINE_X, -POST_Y, CROSSBAR_Z)),
         ((GOAL_LINE_X, POST_Y, CROSSBAR_Z), (GOAL_LINE_X, -POST_Y, CROSSBAR_Z))]


def _seg_dist(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    ab = b - a
    u = np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-9), 0, 1)
    return float(np.linalg.norm(p - (a + u * ab)))


def body_dist(p: np.ndarray, pose: np.ndarray) -> float:
    return min(_seg_dist(p, pose[a], pose[b]) for a, b in BONES)


def frame_dist(p: np.ndarray) -> float:
    return min(_seg_dist(p, np.array(a, float), np.array(b, float)) for a, b in FRAME)


def _fit(t: np.ndarray, xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    A = np.vstack([np.ones_like(t), t]).T
    coef, *_ = np.linalg.lstsq(A, xyz, rcond=None)
    return coef[0], coef[1]


def _turns(v: np.ndarray, w: np.ndarray) -> bool:
    nv, nw = np.linalg.norm(v), np.linalg.norm(w)
    cos = np.dot(v, w) / max(nv * nw, 1e-9)
    return nv >= MIN_SPEED and (cos < np.cos(np.radians(TURN_DEG)) or nw < SPEED_KEEP * nv)


def _split(t, P, ok, k):
    """Lines before and after ok[k], or None if the window has too many gaps."""
    a, b = ok[k - N_IN:k], ok[k:k + N_OUT]
    if len(a) < N_IN or len(b) < N_OUT or t[b[-1]] - t[a[0]] > MAX_SPAN_S:
        return None
    p0, v = _fit(t[a], P[a])
    q0, w = _fit(t[b], P[b])
    sse = (((P[a] - (p0 + np.outer(t[a], v))) ** 2).sum() + ((P[b] - (q0 + np.outer(t[b], w))) ** 2).sum())
    return sse, a, b, p0, v, q0, w


def find_contact(f: pd.DataFrame, pose: np.ndarray, release_t: float, goal_t: float) -> dict | None:
    """f: one shot's frames sorted by frame; pose: (n_frames, 19, 3) cleaned joints
    on the same frames. Returns {"t", "xyz", "by"} with t in the shot's clock."""
    t = f.t.to_numpy()
    P = f[["puck_x", "puck_y", "puck_z"]].to_numpy(float)
    ok = np.flatnonzero(~np.isnan(P).any(axis=1) & (t >= release_t + 0.03) & (t <= goal_t + 0.4))
    for k in range(N_IN, len(ok) - N_OUT + 1):
        first = _split(t, P, ok, k)
        if first is None or not _turns(first[4], first[6]):
            continue
        # the first window to show a turn straddles the hit; take the best split nearby
        fits = [s for kk in range(max(N_IN, k - 2), min(len(ok) - N_OUT + 1, k + 6))
                if (s := _split(t, P, ok, kk)) is not None and _turns(s[4], s[6])]
        _, a, b, p0, v, q0, w = min(fits, key=lambda s: s[0])
        dv, dp = v - w, p0 - q0
        s = -np.dot(dp, dv) / max(np.dot(dv, dv), 1e-9)
        s = float(np.clip(s, t[a[-1]], t[b[0]]))
        c = (p0 + v * s + q0 + w * s) / 2
        c[2] = max(c[2], 0.04)
        i = int(np.argmin(np.abs(t - s)))
        db, dfr = body_dist(c, pose[i]), frame_dist(c)
        if dfr < NEAR_FRAME_FT and dfr < db:
            return {"t": s, "xyz": c, "by": "frame"}
        if db < NEAR_BODY_FT:
            return {"t": s, "xyz": c, "by": "goalie"}
    return None
