"""Where does he sit against published research?

Puts his numbers next to the few published ones that measure something close
to the same thing. The published numbers are typed in by hand in
reports/methods/published_numbers.csv, one row per number, each with its
source and link. Nothing from outside goes into any model here; these are only
for comparison.

Each comparison gets a verdict:
  same measure   both sides measure the same thing in about the same way
  for scale      a related number from a different move or setting; shown so
                 the reader has a sense of size, not to rank him
  context        a number about the game, not about this goalie

What is worked out from his data:
  pass geometry        where the puck is when the pass starts and where the shot
                       is taken; a pass crosses the middle (the royal road) when
                       the two are on opposite sides of the net's centre line
  set rate by width    set at release on passes 15 ft or more across vs shorter
                       (finding 1 in the README)
  shot speed           shot speed along the shot line, from shot_report.csv
  push speed           straight-line hip distance from the pass to where he got
                       set, over the time from his first push (hips at 3 ft/s)
                       to set; only reps where he pushed and got set
  hips after release   hip height at the release, and how far his hips still drop from the release until both
                       knees are on the ice (knee joints under 0.5 ft)

Outputs:
  reports/methods/benchmarks.csv   one row per comparison
  app/data/benchmarks.json         numbers for the web app

Run: PYTHONPATH=src python -m creasegis.benchmarks
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

from .beat_the_pass import puck_path
from .coach_checks import KNEE_DOWN_FT
from .coach_report import WIDE_PASS_FT
from .load import REPO_ROOT, load_all
from .quality import clean_mask
from .tracks import goalie_tracks

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
APP_DATA = REPO_ROOT / "app" / "data"

FT_PER_M = 3.28084
MOVE_FT = 1.0          # a rep "has a lateral move" when his hips end up this far from where they started


def published() -> pd.DataFrame:
    return pd.read_csv(METHODS / "published_numbers.csv").set_index("key")


def pass_sides(r: pd.DataFrame, frames: pd.DataFrame) -> pd.DataFrame:
    """Puck position when the pass starts, and whether the pass crosses the middle."""
    rows = []
    for sid, s in r.iterrows():
        p = puck_path(frames[frames.shot_id == sid])
        i = min(int(np.searchsorted(p.t.to_numpy(), s.pass_t_s)), len(p) - 1)
        x0, y0 = float(p.px.iloc[i]), float(p.py.iloc[i])
        rows.append({"shot_id": sid, "pass_start_x": x0, "pass_start_y": y0,
                     "crosses_middle": bool(np.sign(y0) != np.sign(s.release_y))})
    return pd.DataFrame(rows).set_index("shot_id")


def hips_after_release(r: pd.DataFrame, joints: pd.DataFrame, frames: pd.DataFrame) -> pd.DataFrame:
    """Hip height at the release, and how far (ft) the hips still drop until both knees are on the ice."""
    tracks = goalie_tracks(joints, clean_mask(joints), frames)
    out = {}
    for sid, s in r.iterrows():
        tr = tracks[sid]
        t = tr.t.to_numpy()
        knee = np.fmax(tr.LEFT_KNEE_z.to_numpy(), tr.RIGHT_KNEE_z.to_numpy())
        irel = min(int(np.searchsorted(t, s.release_t)), len(t) - 1)
        down = np.flatnonzero((knee < KNEE_DOWN_FT) & (np.arange(len(t)) >= irel))
        hz = tr.MID_HIP_z.to_numpy()
        out[sid] = (float(hz[irel]), float(hz[irel] - hz[down[0]]) if len(down) else np.nan)
    return pd.DataFrame.from_dict(out, orient="index", columns=["hip_release_ft", "hip_drop_ft"])


def push_speed(r: pd.DataFrame) -> pd.Series:
    m = r.dropna(subset=["set_t_s", "first_push_s"])
    dur = m.set_t_s - (m.pass_t_s + m.first_push_s)
    return (m.hip_straight_ft / dur)[dur > 0].rename("push_avg_fps")


def build():
    r = pd.read_csv(DERIVED / "shot_report.csv").set_index("shot_id")
    _, frames, joints = load_all()
    joints = joints[joints.shot_id.isin(r.index)]
    sides = pass_sides(r, frames)
    drop = hips_after_release(r, joints, frames)
    push = push_speed(r)
    return r, sides, drop, push


def q(x, p):
    return float(np.nanpercentile(x, p))


def comparisons(r, sides, drop, push, pub) -> tuple[pd.DataFrame, dict]:
    v = pub.value
    wide = r[r.wide_pass]
    short = r[~r.wide_pass]
    p_wide = fisher_exact(pd.crosstab(r.wide_pass, r.set_at_release)).pvalue
    lab_fps = v["lab_shot_distance_m"] / (v["lab_shot_flight_ms"] / 1000) * FT_PER_M
    moves = int((r.hip_straight_ft >= MOVE_FT).sum())

    his = {
        "n": int(len(r)),
        "pass_start_below_line": int((sides.pass_start_x > 89.0).sum()),
        "crosses_middle": int(sides.crosses_middle.sum()),
        "pass_start_abs_y_ft": round(float(sides.pass_start_y.abs().median()), 1),
        "wide_ft": WIDE_PASS_FT,
        "set_wide": [int(wide.set_at_release.sum()), int(len(wide))],
        "set_short": [int(short.set_at_release.sum()), int(len(short))],
        "p_wide": round(float(p_wide), 3),
        "shot_fps": round(float(r.speed_fps.median()), 1),
        "shot_fps_iqr": [round(q(r.speed_fps, 25), 1), round(q(r.speed_fps, 75), 1)],
        "lab_shot_fps": round(float(lab_fps), 1),
        "push_fps": round(float(push.median()), 1),
        "push_fps_iqr": [round(q(push, 25), 1), round(q(push, 75), 1)],
        "push_n": int(push.notna().sum()),
        "peak_hip_fps": round(float(r.peak_hip_speed_fps.median()), 1),
        "slide_fps": [round(v["butterfly_slide_low_ms"] * FT_PER_M, 1), round(v["butterfly_slide_high_ms"] * FT_PER_M, 1)],
        "drop_fps": round(v["butterfly_drop_ms"] * FT_PER_M, 1),
        "hip_release_ft": round(float(drop.hip_release_ft.median()), 1),
        "hip_drop_in": round(float(drop.hip_drop_ft.median()) * 12, 1),
        "hip_drop_n": int(drop.hip_drop_ft.notna().sum()),
        "moves": moves,
        "nhl_moves_game": float(v["nhl_lateral_moves_game"]),
        "nhl": {k: float(v[k]) for k in ["nhl_behind_net_sh_2025", "nhl_forecheck_sh_2025", "nhl_royal_road_sh_2025",
                                         "nhl_royal_road_sh_2016", "nhl_behind_net_sh_2016", "nhl_no_pass_sh"]},
    }
    rows = [
        {"measure": "Shot speed (median)", "his": his["shot_fps"], "published": his["lab_shot_fps"], "unit": "ft/s",
         "verdict": "same measure", "source": "lab_shot_flight_ms",
         "note": "Published value is 10 m over the 361 ms flight time, so a floor: deflected shots travel a little more than 10 m."},
        {"measure": "Sideways speed, start of push to set (median)", "his": his["push_fps"],
         "published": f"{his['slide_fps'][0]} to {his['slide_fps'][1]}", "unit": "ft/s",
         "verdict": "for scale", "source": "butterfly_slide_low_ms",
         "note": "He moves upright (T-push or shuffle); the published move is a butterfly slide by one goalie on synthetic ice."},
        {"measure": "Lateral moves", "his": his["moves"], "published": his["nhl_moves_game"], "unit": "per practice / per NHL game",
         "verdict": "context", "source": "nhl_lateral_moves_game",
         "note": "His count is reps where his hips ended 1 ft or more from where they started."},
        {"measure": "Passes in the drill that start below the goal line", "his": his["pass_start_below_line"], "published": np.nan,
         "unit": f"of {his['n']}", "verdict": "context", "source": "nhl_behind_net_sh_2025",
         "note": "NHL trackers: 15.0% shooting after a behind-the-net pass vs 8.6% on all forecheck shots (2025 playoffs, 5v5)."},
        {"measure": "Passes that cross the middle (royal road)", "his": his["crosses_middle"], "published": np.nan,
         "unit": f"of {his['n']}", "verdict": "context", "source": "nhl_royal_road_sh_2016",
         "note": "So royal road numbers do not describe this drill."},
        {"measure": "Butterfly drop speed", "his": np.nan, "published": his["drop_fps"], "unit": "ft/s",
         "verdict": "not compared", "source": "butterfly_drop_ms",
         "note": f"Published drop starts from a full stance. He is already sunk at the release (hips {his['hip_release_ft']} ft up); they only drop another {his['hip_drop_in']} in (median)."},
        {"measure": "Gaze before the shot", "his": np.nan, "published": np.nan, "unit": "",
         "verdict": "not compared", "source": "gaze_eye_tracker",
         "note": "Published studies use eye trackers. This data has head direction only, not where the eyes look."},
    ]
    t = pd.DataFrame(rows)
    t["citation"] = [pub.loc[k, "source"] for k in t.source]
    t["url"] = [pub.loc[k, "url"] for k in t.source]
    return t, his


def main() -> None:
    pub = published()
    r, sides, drop, push = build()
    t, his = comparisons(r, sides, drop, push, pub)
    t.to_csv(METHODS / "benchmarks.csv", index=False)
    APP_DATA.mkdir(parents=True, exist_ok=True)
    (APP_DATA / "benchmarks.json").write_text(json.dumps(his, separators=(",", ":")))
    pd.set_option("display.width", 200)
    print(t[["measure", "his", "published", "unit", "verdict"]].to_string(index=False))
    print(json.dumps(his, indent=1))


if __name__ == "__main__":
    main()
