"""Open net in goals: how often would a shot find the net he left open?

Square inches are hard to weigh, so this turns each rep's open net into a
scoring chance. Where shots go comes from the drill itself: the 73 points where
the puck crossed the goal-line plane, misses included, mirrored so the near and
far post line up and smoothed with a Gaussian kernel. For each rep the chance
is the share of that spread landing in the net he left open at release. Doing
the same with the goalie moved to the ideal spot gives the chance he would
have allowed there, and the difference is what his position cost.

Each rep's chance leaves its own shot out of the spread, so it can be checked
against what that shot actually did (target_exposed: the puck crossed the goal
line in the open net, seen from the release).

This is the chance the puck is on target into open net at the moment it
leaves the stick, before the goalie reacts. Many of those he still saves, so
read it as a scoring chance, not a goal.

Sensitivity: kernel bandwidth halved and doubled, and a second aim model where
shooters aim at the centre of the biggest hole with a circular error sized so
the share of shots on net matches this drill.

Outputs:
  data/derived/goals.csv            per shot: chance now, chance from the ideal spot, cost
  reports/methods/goals.csv         session summaries with 95% bootstrap intervals
  reports/methods/goals_check.csv   check against actual outcomes, and the sensitivity runs

Run: PYTHONPATH=src python -m creasegis.goals
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from shapely import contains_xy
from shapely.geometry import MultiPolygon

from .events import detect_all
from .expected_ready import auc
from .load import REPO_ROOT, load_all
from .positioning import FIXES, place, release_inputs
from .quality import clean_mask
from .tracks import goalie_tracks
from .viewshed import NET, body_shapes, project_to_net

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
N_DRAW = 4000          # simulated shots per rep
N_BOOT = 4000
RNG = np.random.default_rng(73)


def open_net(pose: np.ndarray, eye: np.ndarray):
    return NET.difference(project_to_net(body_shapes(pose), eye))


def near_sign(release_y: float) -> float:
    """+1 maps net y so that positive is toward the shooter's near post."""
    return 1.0 if release_y >= 0 else -1.0


def landing_points(r: pd.DataFrame) -> np.ndarray:
    """Where each shot crossed the goal-line plane, as (near-side y, height)."""
    s = r.release_y.map(near_sign).to_numpy()
    return np.column_stack([r.goal_y.to_numpy() * s, np.clip(r.goal_z.to_numpy(), 0, None)])


def scott_bandwidth(pts: np.ndarray) -> np.ndarray:
    return pts.std(axis=0, ddof=1) * len(pts) ** (-1 / 6)


def draws_from(pts: np.ndarray, bw: np.ndarray, n: int) -> np.ndarray:
    idx = RNG.integers(0, len(pts), n)
    out = pts[idx] + RNG.normal(0, 1, (n, 2)) * bw
    out[:, 1] = np.abs(out[:, 1])          # the ice reflects: no shots below it
    return out


def chance(geom, draws_near: np.ndarray, release_y: float) -> float:
    y = draws_near[:, 0] * near_sign(release_y)
    return float(contains_xy(geom, y, draws_near[:, 1]).mean())


def biggest_hole_centre(geom) -> tuple[float, float]:
    parts = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom]
    big = max(parts, key=lambda g: g.area)
    p = big.representative_point() if big.area > 0 else NET.centroid
    return p.x, p.y


def boot_ci(x: np.ndarray) -> tuple[float, float]:
    m = [x[RNG.integers(0, len(x), len(x))].mean() for _ in range(N_BOOT)]
    return tuple(np.percentile(m, [2.5, 97.5]))


def geometry(r: pd.DataFrame) -> pd.DataFrame:
    shots, frames, joints = load_all()
    events = detect_all(frames)
    inp = release_inputs(joints, frames, events, goalie_tracks(joints, clean_mask(joints), frames))
    depth = r.set_index("shot_id").ideal_depth_ft
    rows = []
    for row in inp.itertuples():
        if row.shot_id not in depth.index or pd.isna(depth[row.shot_id]):
            continue
        ghost = place(row.pose, row.puck_xy, row.facing, FIXES, depth[row.shot_id])
        rows.append({"shot_id": row.shot_id, "open_now": open_net(row.pose, row.eye), "open_ideal": open_net(ghost, row.eye)})
    return pd.DataFrame(rows)


def simulate(r: pd.DataFrame, g: pd.DataFrame, bw_scale: float = 1.0) -> pd.DataFrame:
    pts = landing_points(r)
    out = []
    for i, row in enumerate(r.itertuples()):
        others = np.delete(pts, i, axis=0)          # leave this shot out of its own spread
        d = draws_from(others, scott_bandwidth(others) * bw_scale, N_DRAW)
        geo = g.loc[row.shot_id]
        out.append({"shot_id": row.shot_id, "p_now": chance(geo.open_now, d, row.release_y),
                    "p_ideal": chance(geo.open_ideal, d, row.release_y)})
    return pd.DataFrame(out)


def aim_at_hole(r: pd.DataFrame, g: pd.DataFrame) -> pd.DataFrame:
    """Shooters aim at the biggest hole; circular error sized to this drill's on-net share."""
    on_net_rate = r.on_net.astype(str).str.lower().eq("true").mean()
    unit = RNG.normal(0, 1, (N_DRAW, 2))

    def run(sigma):
        rows = []
        for row in r.itertuples():
            geo = g.loc[row.shot_id]
            res = {"shot_id": row.shot_id}
            for key, shape in (("now", geo.open_now), ("ideal", geo.open_ideal)):
                cx, cy = biggest_hole_centre(shape)
                pts = np.column_stack([cx + sigma * unit[:, 0], np.abs(cy + sigma * unit[:, 1])])
                res[f"p_{key}"] = float(contains_xy(shape, pts[:, 0], pts[:, 1]).mean())
                if key == "now":
                    res["on_net"] = float(contains_xy(NET, pts[:, 0], pts[:, 1]).mean())
            rows.append(res)
        return pd.DataFrame(rows)

    lo, hi = 0.05, 6.0
    for _ in range(30):                              # bisection on the error size
        mid = (lo + hi) / 2
        if run(mid).on_net.mean() > on_net_rate:
            lo = mid
        else:
            hi = mid
    res = run((lo + hi) / 2)
    res.attrs["sigma_ft"] = (lo + hi) / 2
    res.attrs["on_net_rate"] = on_net_rate
    return res


def summarize(df: pd.DataFrame, label: str) -> list[dict]:
    rows = []
    groups = {
        "all shots": np.ones(len(df), bool),
        "set at release": df.set_at_release.to_numpy(),
        "still sliding at release": (df.not_set_reason == "still moving").to_numpy(),
        "passes 15+ ft across": (df.pass_lateral_ft >= 15).to_numpy(),
        "passes under 15 ft": (df.pass_lateral_ft < 15).to_numpy(),
    }
    for name, m in groups.items():
        for col, what in (("p_now", "chance into open net, where he was"), ("p_ideal", "chance from the ideal spot"),
                          ("cost", "cost of his position")):
            x = 100 * df.loc[m, col].to_numpy()
            lo, hi = boot_ci(x)
            rows.append({"model": label, "group": name, "measure": what, "n": int(m.sum()),
                         "per_100_shots": x.mean(), "ci_low": lo, "ci_high": hi})
    return rows


def main() -> None:
    r = pd.read_csv(DERIVED / "shot_report.csv").dropna(subset=["goal_y", "goal_z", "ideal_depth_ft"]).reset_index(drop=True)
    r["set_at_release"] = r.set_at_release.astype(str).str.lower().eq("true")
    g = geometry(r).set_index("shot_id")
    r = r[r.shot_id.isin(g.index)].reset_index(drop=True)

    # geometry check: the open net here must match the report's exposed_actual_pct
    pct = np.array([100 * g.loc[s].open_now.area / NET.area for s in r.shot_id])
    max_dev = float(np.max(np.abs(pct - r.exposed_actual_pct.to_numpy())))

    base = simulate(r, g)
    df = r.merge(base, on="shot_id")
    df["cost"] = df.p_now - df.p_ideal
    df[["shot_id", "p_now", "p_ideal", "cost"]].assign(
        goal_chance_pct=lambda d: (100 * d.p_now).round(1),
        goal_chance_ideal_pct=lambda d: (100 * d.p_ideal).round(1),
        goal_chance_cost_pct=lambda d: (100 * d.cost).round(1),
    ).drop(columns=["p_now", "p_ideal", "cost"]).to_csv(DERIVED / "goals.csv", index=False)

    rows = summarize(df, "shot spread from this drill")

    # check against what each shot actually did
    actual = df.target_exposed.astype(str).str.lower().eq("true") & df.on_net.astype(str).str.lower().eq("true")
    y = actual.to_numpy(float)
    check = [{"check": "AUC: chance vs puck actually went into open net", "value": auc(y, df.p_now.to_numpy()), "n": len(y)},
             {"check": "mean predicted chance (%)", "value": 100 * df.p_now.mean(), "n": len(y)},
             {"check": "actual share into open net (%)", "value": 100 * y.mean(), "n": len(y)},
             {"check": "max difference from exposed_actual_pct (points)", "value": max_dev, "n": len(y)}]

    for scale in (0.5, 2.0):
        s = r.merge(simulate(r, g, scale), on="shot_id")
        s["cost"] = s.p_now - s.p_ideal
        rows += [x for x in summarize(s, f"bandwidth x{scale}") if x["group"] in ("all shots", "still sliding at release", "set at release")]
    aimed = aim_at_hole(r, g)
    check.append({"check": "aim-at-hole model: aiming error, ft (sized to this drill's on-net share)",
                  "value": aimed.attrs["sigma_ft"], "n": len(y)})
    check.append({"check": "share of shots on net in this drill (%)", "value": 100 * aimed.attrs["on_net_rate"], "n": len(y)})
    hole = r.merge(aimed.drop(columns="on_net"), on="shot_id")
    hole["cost"] = hole.p_now - hole.p_ideal
    rows += [x for x in summarize(hole, "aim at the biggest hole") if x["group"] in ("all shots", "still sliding at release", "set at release")]

    out = pd.DataFrame(rows)
    out.round(3).to_csv(METHODS / "goals.csv", index=False)
    pd.DataFrame(check).round(4).to_csv(METHODS / "goals_check.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_rows", 200):
        print(out.round(1).to_string(index=False))
        print(pd.DataFrame(check).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
