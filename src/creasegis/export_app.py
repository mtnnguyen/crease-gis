"""Write the compact JSON files the coach web app in app/ reads.

Outputs (app/data/):
  shots.json        one record per detected shot: location, metrics, hot/cold clusters
  tracks/<id>.json  30 Hz cleaned goalie keypoints, puck, hip speed, release index, shot line,
                    and where the shot first hit the goalie or the frame (contact.py)
  silhouettes.json  goalie shadow and exposed net on the net plane at release (shooter's view)

Metrics come from data/derived/shot_report.csv when it exists. Columns it lacks
are filled from viewshed_release, reachability, readiness and hotspots, so the
app works with either. Any metric without a hot/cold column gets Gi* computed
here with the same settings as hotspots.py.

Run: PYTHONPATH=src python -m creasegis.export_app
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import savgol_filter
from shapely.geometry import MultiPolygon, Polygon, box

from .contact import find_contact
from .events import detect_all
from .hotspots import K, PERMUTATIONS, SEED
from .load import CROSSBAR_Z, GOAL_LINE_X, JOINTS, POST_Y, REPO_ROOT, joint_array, load_all
from .readiness import SET_SPEED
from .tracks import SG_ORDER, SG_WINDOW, goalie_tracks
from .viewshed import CFG, NET, body_shapes, clean_joints, project_to_net

DERIVED = REPO_ROOT / "data" / "derived"
OUT = REPO_ROOT / "app" / "data"

PRE_S = 2.5     # replay starts this long before the shooter receives the pass
POST_S = 1.0    # and ends this long after the puck reaches the goal line
VIEW_BOX = box(-9, -1, 9, 8)   # part of the net plane drawn in the shooter's view

# Canonical app key -> ways the column may be named. Each entry is a tuple of
# tokens that must all appear in the column name; the first match wins.
FIELDS = {
    "exposed": [("exposed_actual_pct",), ("exposed_net_pct",)],
    "ghost": [("ideal", "exposed"), ("ghost", "exposed"), ("ideal", "pct"), ("ghost", "pct"), ("ghost",)],
    "gap": [("positioning_gap",), ("gap", "total"), ("gap_pct",), ("gap",)],
    "gap_angle": [("gap_angle_pct",), ("gap", "angle")],
    "gap_square": [("gap_square_pct",), ("gap", "square")],
    "gap_depth": [("gap_depth_pct",), ("gap", "depth")],
    "btp": [("btp_margin_s",), ("btp",), ("beat", "pass")],
    "threat": [("shot_threat",), ("threat",)],
    "readiness": [("readiness",)],
    "xready": [("xready_pct",)],
    "xgoal": [("goal_chance_pct",)],
    "xgoal_ideal": [("goal_chance_ideal_pct",)],
    "reaction": [("reaction_margin_s",)],
    "exposed_arrival": [("exposed_at_arrival_pct",)],
    "set_time": [("set_time_s",)],
    "stillness": [("stillness_fps",)],
    "squareness": [("squareness_deg",)],
    "depth": [("depth_ft",)],
    "centering": [("centering_ft",)],
    "depth_err": [("depth_error_ft",)],
    "speed": [("speed_fps",)],
    "dist": [("shot_distance_ft",)],
    "angle": [("shot_angle_deg",)],
    "five_hole": [("exp_five_hole",)],
    "near_high": [("exp_near_high",)],
    "far_high": [("exp_far_high",)],
    "near_low": [("exp_near_low",)],
    "far_low": [("exp_far_low",)],
    "goal_y": [("goal_y",)],
    "goal_z": [("goal_z",)],
    "rx": [("release_x",)],
    "ry": [("release_y",)],
}
TEXT_FIELDS = {"side": "shooter_side", "saving_part": "saving_part", "goalie_side": "goalie_side",
               "not_set": "not_set_reason"}
BOOL_FIELDS = {"on_net": "on_net", "target_exposed": "target_exposed", "beat_max": "unsaveable_max_effort"}
SKIP_SUFFIXES = ("_cluster", "_gi_z", "_gi_p", "_z", "_p", "_lo", "_hi", "_rank", "_ci")

# Metrics the ice map can colour by. "worse" is the direction that is bad for
# the goalie, so hot spots always mean "worse for him here".
MAP_METRICS = {"exposed": 1, "gap": 1, "btp": -1, "threat": 1, "readiness": -1, "reaction": -1}
# Cluster columns already computed upstream (hotspots.py) for some metrics.
KNOWN_CLUSTERS = {"exposed": ["exposed_net_pct_cluster"], "readiness": ["unreadiness_cluster", "readiness_cluster"],
                  "reaction": ["time_pressure_s_cluster", "reaction_margin_s_cluster"],
                  "gap": ["gap_in2_cluster"], "btp": ["late_s_cluster"], "threat": ["shot_threat_cluster"]}


def find_column(cols: list[str], specs: list[tuple[str, ...]], key: str = "") -> str | None:
    usable = [c for c in cols if not c.endswith(SKIP_SUFFIXES)]
    if key == "gap":   # the total, not one of its components
        usable = [c for c in usable if not any(p in c for p in ("angle", "square", "depth"))]
    for spec in specs:
        exact = [c for c in cols if c == spec[0]] if len(spec) == 1 else []
        hits = exact or [c for c in usable if all(tok in c.lower() for tok in spec)]
        if hits:
            return hits[0]
    return None


def load_metrics(derived=DERIVED) -> tuple[pd.DataFrame, str]:
    fallback = [("viewshed_release.csv", None), ("reachability.csv", None), ("readiness.csv", None),
                ("hotspots.csv", "_cluster"), ("hotspots_v2.csv", "_cluster"), ("expected_ready.csv", "xready_pct"), ("goals.csv", "_pct")]
    report = derived / "shot_report.csv"
    if report.exists():
        df, source = pd.read_csv(report), "shot_report"
    else:
        df, source = pd.read_csv(derived / "viewshed_release.csv"), "fallback"
    for name, only in fallback:
        path = derived / name
        if not path.exists():
            continue
        extra = pd.read_csv(path)
        keep = [c for c in extra.columns if c not in df.columns and (only is None or c.endswith(only))]
        if keep:
            df = df.merge(extra[["shot_id", *keep]], on="shot_id", how="left")
    return df, source


def gi_star_clusters(values: np.ndarray, coords: np.ndarray) -> list[str]:
    from esda.getisord import G_Local
    from libpysal.weights import KNN

    w = KNN.from_array(coords, k=K)
    w.transform = "r"
    g = G_Local(values, w, star=True, permutations=PERMUTATIONS, seed=SEED)
    return np.select([(g.p_sim < 0.05) & (g.Zs > 0), (g.p_sim < 0.05) & (g.Zs < 0)], ["hot", "cold"], "ns").tolist()


def shot_records(df: pd.DataFrame) -> tuple[list[dict], dict, dict]:
    cols = list(df.columns)
    mapping = {key: find_column(cols, specs, key) for key, specs in FIELDS.items()}
    out = pd.DataFrame({"id": df.shot_id})
    out["seq"] = df.shot_id.str.extract(r"S(\d+)")[0].astype(int)
    for key, col in mapping.items():
        if col is not None:
            out[key] = pd.to_numeric(df[col], errors="coerce")
    for key, col in {**TEXT_FIELDS, **BOOL_FIELDS}.items():
        if col in df.columns:
            out[key] = df[col]
    for key in BOOL_FIELDS:
        if key in out:
            out[key] = out[key].map(lambda v: None if pd.isna(v) else str(v).lower() == "true")

    clusters = {}
    coords = df[["release_x", "release_y"]].to_numpy(dtype=float)
    for key, sign in MAP_METRICS.items():
        if key not in out or out[key].isna().all():
            continue
        src = mapping[key]
        names = [f"{src}_cluster", f"{key}_cluster", *KNOWN_CLUSTERS.get(key, [])]
        have = next((c for c in names if c in df.columns), None)
        if have is not None:
            clusters[key] = df[have].fillna("ns").tolist()
        else:
            vals = out[key].to_numpy(dtype=float)
            ok = ~np.isnan(vals)
            res = np.array(["ns"] * len(vals), dtype=object)
            res[ok] = gi_star_clusters(sign * vals[ok], coords[ok])
            clusters[key] = res.tolist()
    for key, cl in clusters.items():
        out[f"cl_{key}"] = [{"hot": "h", "cold": "c"}.get(c, "") for c in cl]

    out = out.sort_values("seq")
    records = []
    for row in out.to_dict("records"):
        rec = {}
        for k, v in row.items():
            if isinstance(v, float):
                if np.isnan(v):
                    continue
                v = round(v, 3 if k in ("btp", "reaction", "set_time") else 2)
            if v == "" or v is None:
                continue
            rec[k] = v
        records.append(rec)
    used = {k: v for k, v in mapping.items() if v is not None and k in out}
    return records, used, {k: True for k in clusters}


def hip_speed(arr: np.ndarray, t: np.ndarray) -> np.ndarray:
    hip = arr[:, JOINTS.index("MID_HIP"), :2]
    dt = float(np.median(np.diff(t)))
    v = savgol_filter(hip, SG_WINDOW, SG_ORDER, deriv=1, delta=dt, axis=0)
    return np.hypot(v[:, 0], v[:, 1])


def fill_gaps(arr: np.ndarray) -> np.ndarray:
    flat = pd.DataFrame(arr.reshape(len(arr), -1)).interpolate(limit_direction="both")
    return flat.to_numpy().reshape(arr.shape)


def rings(geom) -> list[list[list[float]]]:
    """Shapely (Multi)Polygon -> list of polygons, each a list of flat [y0, z0, y1, z1, ...] rings."""
    if geom.is_empty:
        return []
    geom = geom.simplify(0.01)
    polys = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom] if isinstance(geom, Polygon) else \
        [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]
    out = []
    for p in polys:
        if p.area < 1e-4:
            continue
        rs = [p.exterior, *p.interiors]
        out.append([[round(float(c), 2) for xy in r.coords[:-1] for c in xy] for r in rs])
    return out


def r2(a) -> list:
    return np.round(np.asarray(a, dtype=float), 2).tolist()


def ghost_poses(df: pd.DataFrame, frames: pd.DataFrame, joints: pd.DataFrame, events: pd.DataFrame) -> dict:
    """Release pose moved to the ideal position (positioning.place), when the report has ideal depths."""
    if "ideal_depth_ft" not in df.columns:
        return {}
    from .positioning import FIXES, place, release_inputs
    from .quality import clean_mask

    inp = release_inputs(joints, frames, events, goalie_tracks(joints, clean_mask(joints), frames))
    depth = df.set_index("shot_id").ideal_depth_ft.dropna()
    return {r.shot_id: place(r.pose, r.puck_xy, r.facing, FIXES, depth[r.shot_id])
            for r in inp.itertuples() if r.shot_id in depth.index}


def export_tracks(frames: pd.DataFrame, joints: pd.DataFrame, events: pd.DataFrame,
                  ghosts: dict, pass_times: dict) -> tuple[dict, int]:
    tdir = OUT / "tracks"
    if tdir.exists():
        shutil.rmtree(tdir)
    tdir.mkdir(parents=True)
    silhouettes, total = {}, 0
    for e in events.itertuples(index=False):
        f = frames[frames.shot_id == e.shot_id].sort_values("frame").reset_index(drop=True)
        arr = clean_joints(fill_gaps(joint_array(joints, e.shot_id)), CFG["glitch_tol"])
        fnums, t = f.frame.to_numpy(), f.t.to_numpy()
        i_rel = int(np.searchsorted(fnums, e.release_frame))
        i_rec = int(np.searchsorted(fnums, e.reception_frame))

        eye = np.array([e.release_x, e.release_y, max(e.release_z, 0.1)])
        shadow = project_to_net(body_shapes(arr[i_rel]), eye)
        silhouettes[e.shot_id] = {"body": rings(shadow.intersection(VIEW_BOX)),
                                  "open": rings(NET.difference(shadow))}
        ghost = ghosts.get(e.shot_id)
        if ghost is not None:
            silhouettes[e.shot_id]["ghost"] = rings(project_to_net(body_shapes(ghost), eye).intersection(VIEW_BOX))

        hs = hip_speed(arr, t)
        start = max(0, int(np.searchsorted(t, t[i_rec] - PRE_S)))
        end = min(len(t) - 1, int(np.searchsorted(t, e.goal_t + POST_S)))
        start += (i_rel - start) % 2          # keep the release frame on the 30 Hz grid
        idx = np.arange(start, end + 1, 2)
        puck = f[["puck_x", "puck_y", "puck_z"]].to_numpy()[idx]
        rel_i = int(np.flatnonzero(idx == i_rel)[0])
        track = {
            "id": e.shot_id,
            "t": np.round(t[idx] - t[i_rel], 3).tolist(),
            "rel": rel_i,
            "rec": int(np.argmin(np.abs(idx - i_rec))),
            "goal": int(np.argmin(np.abs(t[idx] - e.goal_t))),
            "j": [r2(fr.ravel()) for fr in arr[idx]],
            "p": [None if np.isnan(p).any() else r2(p) for p in puck],
            "hs": np.round(hs[idx], 1).tolist(),
            "line": [r2([e.release_x, e.release_y, max(e.release_z, 0.0)]),
                     r2([GOAL_LINE_X, e.goal_y, e.goal_z])],
        }
        if ghost is not None:
            track["ghost"] = r2(ghost.ravel())
        hit = find_contact(f, arr, e.release_t, e.goal_t)
        if hit is not None:
            track["hit"] = {"t": round(hit["t"] - t[i_rel], 3), "at": r2(hit["xyz"]), "by": hit["by"]}
        if e.shot_id in pass_times:
            track["pass"] = int(np.argmin(np.abs(t[idx] - pass_times[e.shot_id])))
        text = json.dumps(track, separators=(",", ":"))
        (tdir / f"{e.shot_id}.json").write_text(text)
        total += len(text)
    return silhouettes, total


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--derived", type=Path, default=DERIVED, help="folder with the derived CSVs")
    args = ap.parse_args()
    shots, frames, joints = load_all()
    events = detect_all(frames)
    df, source = load_metrics(args.derived)
    df = df[df.shot_id.isin(events.shot_id)].reset_index(drop=True)
    OUT.mkdir(parents=True, exist_ok=True)

    records, used, clustered = shot_records(df)
    meta = {
        "source": source,
        "n_shots": len(records),
        "n_sequences": len(shots),
        "goalie": shots.participant_id.iloc[0],
        "session_date": shots.session_date.iloc[0],
        "columns": used,
        "clusters": clustered,
        "set_speed_fps": SET_SPEED,
        "net": {"goal_line_x": GOAL_LINE_X, "post_y": POST_Y, "crossbar_z": CROSSBAR_Z},
        "joints": JOINTS,
        "hotspot_method": f"Getis-Ord Gi*, k={K} nearest neighbours, {PERMUTATIONS} permutations, p < 0.05",
    }
    (OUT / "shots.json").write_text(json.dumps({"meta": meta, "shots": records}, separators=(",", ":")))

    # time the pass left the passer's stick, in sequence seconds
    passes = df.set_index("shot_id").pass_t_s.dropna().to_dict() if "pass_t_s" in df else {}
    silhouettes, track_bytes = export_tracks(frames, joints, events, ghost_poses(df, frames, joints, events), passes)
    (OUT / "silhouettes.json").write_text(json.dumps(silhouettes, separators=(",", ":")))

    sizes = {p.name: p.stat().st_size for p in OUT.glob("*.json")}
    print(f"source: {source}; {len(records)} shots; columns mapped: {sorted(used)}")
    print(f"clusters: {sorted(clustered)}")
    print(f"sizes: {sizes}, tracks total {track_bytes / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
