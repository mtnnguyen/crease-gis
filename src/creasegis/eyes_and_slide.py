"""Two coach questions: do his eyes lead his push, and where do shots go when he's late?

Eyes. His head facing is the direction from the midpoint of his ears to his
nose, in the horizontal plane (the eye joints sit too close to the nose to give
a direction of their own). For each rep:

  head on shooter    first time after the pass starts that his head points
                     within ON_TARGET_DEG of the spot the shot is taken from
  puck still off     how far the puck's bearing (seen from his head) still is
                     from the shooter at that moment: how far ahead of the
                     puck his eyes are
  head turn start    first time his head has turned TURN_START_DEG from where
                     it pointed when the pass started
  push start         first_push_s from beat_the_pass.py (hips reach 3 ft/s)
  shoulders on       same as head on shooter, for the facing square to his
                     shoulder line

Then: does starting the head turn before the push go with being set in time,
once the time he had (release_t) and how far the pass moved the puck across
his view (pass_angle_change_deg) are accounted for?

Shots against the slide. He is sliding at release when his hips are moving
sideways at SLIDE_SPEED or more, or moved SLIDE_MOVE_FT sideways in the last
SLIDE_WINDOW_S. The short side is the post on the shooter's side. A shot goes
"behind" his slide when it crosses the goal line on the side he is moving away
from, measured from his hips. We compare late reps (not set at release) with
set reps.

Outputs:
  data/derived/eyes_and_slide.csv          per shot
  reports/methods/eyes_and_slide_tests.csv tests quoted in eyes_and_slide.md
  app/data/eyes_and_slide.json             headline numbers for the web app

Run: PYTHONPATH=src python -m creasegis.eyes_and_slide
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.stats import fisher_exact

from .load import REPO_ROOT, load_all
from .quality import clean_mask
from .tracks import masked_wide, smooth_shot

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
APP_DATA = REPO_ROOT / "app" / "data"

ON_TARGET_DEG = 10.0
TURN_START_DEG = 10.0
SLIDE_SPEED = 1.0       # ft/s sideways at release
SLIDE_MOVE_FT = 0.15    # or this far sideways ...
SLIDE_WINDOW_S = 0.3    # ... in the last 0.3 s before release

HEAD_JOINTS = ["NOSE", "LEFT_EAR", "RIGHT_EAR", "LEFT_SHOULDER", "RIGHT_SHOULDER", "MID_HIP"]


def wrap(a):
    return (np.asarray(a) + 180.0) % 360.0 - 180.0


def bearing(dx, dy):
    """Direction in degrees, 0 = straight out from the net (-x), + toward +y."""
    return np.degrees(np.arctan2(dy, -dx))


def first_time(t, mask, t0):
    idx = np.flatnonzero(mask & (t >= t0))
    return float(t[idx[0]] - t0) if len(idx) else np.nan


def rep_row(tr: pd.DataFrame, puck: pd.DataFrame, s: pd.Series) -> dict:
    t = tr.t.to_numpy()
    ex = (tr.LEFT_EAR_x + tr.RIGHT_EAR_x).to_numpy() / 2
    ey = (tr.LEFT_EAR_y + tr.RIGHT_EAR_y).to_numpy() / 2
    head = bearing(tr.NOSE_x.to_numpy() - ex, tr.NOSE_y.to_numpy() - ey)
    # facing square to the shoulder line, on the side that faces out from the net
    sx = (tr.LEFT_SHOULDER_x - tr.RIGHT_SHOULDER_x).to_numpy()
    sy = (tr.LEFT_SHOULDER_y - tr.RIGHT_SHOULDER_y).to_numpy()
    shoulders = bearing(-sy, sx)
    shoulders = np.where(np.abs(wrap(shoulders - head)) > 90, wrap(shoulders + 180), shoulders)

    to_shooter = bearing(s.release_x - ex, s.release_y - ey)
    px = puck.px.reindex(tr.index).to_numpy()
    py = puck.py.reindex(tr.index).to_numpy()
    to_puck = bearing(px - ex, py - ey)

    t0 = float(s.pass_t_s)
    i0 = int(np.searchsorted(t, t0))
    irel = min(int(np.searchsorted(t, s.release_t)), len(t) - 1)
    head_err = np.abs(wrap(head - to_shooter))
    on = first_time(t, head_err < ON_TARGET_DEG, t0)
    i_on = int(np.searchsorted(t, t0 + on)) if np.isfinite(on) else None
    sh_on = first_time(t, np.abs(wrap(shoulders - to_shooter)) < ON_TARGET_DEG, t0)
    turn = first_time(t, np.abs(wrap(head - head[i0])) >= TURN_START_DEG, t0)

    hy = tr.MID_HIP_y.to_numpy()
    vy = tr.MID_HIP_y_v.to_numpy()
    ib = int(np.searchsorted(t, s.release_t - SLIDE_WINDOW_S))
    moved = hy[irel] - hy[ib]
    if abs(vy[irel]) >= SLIDE_SPEED:
        slide = np.sign(vy[irel])
    elif abs(moved) >= SLIDE_MOVE_FT:
        slide = np.sign(moved)
    else:
        slide = 0.0
    short = np.sign(s.release_y)
    return {
        "shot_id": s.name,
        "head_on_shooter_s": on,
        "puck_off_shooter_deg": float(abs(wrap(to_puck[i_on] - to_shooter[i_on]))) if i_on is not None else np.nan,
        "puck_arrives_s": float(s.pass_time_s),
        "head_turn_start_s": turn,
        "push_start_s": float(s.first_push_s) if pd.notna(s.first_push_s) else np.nan,
        "shoulders_on_shooter_s": sh_on,
        "head_off_shooter_release_deg": float(head_err[irel]),
        "set_at_release": bool(s.set_at_release),
        "release_t": float(s.release_t),
        "pass_angle_change_deg": float(s.pass_angle_change_deg),
        "angle_offset_short_ft": float(s.angle_offset_short_ft),
        "sliding": bool(slide != 0),
        "slide_to_short_side": bool(slide != 0 and slide == short),
        "on_net": bool(s.on_net),
        "shot_short_side": bool(np.sign(s.goal_y) == short),
        "shot_behind_slide": bool(slide != 0 and np.sign(s.goal_y - hy[irel]) == -slide),
    }


def build() -> pd.DataFrame:
    r = pd.read_csv(DERIVED / "shot_report.csv").set_index("shot_id")
    _, frames, joints = load_all()
    joints = joints[joints.shot_id.isin(r.index)]
    keep = joints[joints.joint.isin(HEAD_JOINTS)]
    mask = clean_mask(joints)
    w = masked_wide(keep, mask[mask.joint.isin(HEAD_JOINTS)])
    rows = []
    for sid, g in w.groupby(level="shot_id"):
        tr = smooth_shot(g.droplevel("shot_id"))
        f = frames[frames.shot_id == sid].set_index("frame")
        tr["t"] = f.t.reindex(tr.index)
        puck = pd.DataFrame({
            "px": f.puck_x.interpolate(limit_area="inside").bfill().ffill(),
            "py": f.puck_y.interpolate(limit_area="inside").bfill().ffill(),
        })
        rows.append(rep_row(tr, puck, r.loc[sid]))
    d = pd.DataFrame(rows)
    d["head_before_push_s"] = d.push_start_s - d.head_turn_start_s
    d["head_before_shoulders_s"] = d.shoulders_on_shooter_s - d.head_on_shooter_s
    return d


def fisher_row(name, a, b, groups="late vs set") -> dict:
    """a, b: boolean series for the two groups; k of n reps where it is true."""
    table = [[int(a.sum()), int((~a).sum())], [int(b.sum()), int((~b).sum())]]
    return {"test": name, "groups": groups, "a_k": table[0][0], "a_n": len(a), "b_k": table[1][0], "b_n": len(b),
            "p": fisher_exact(table).pvalue}


def tests(d: pd.DataFrame) -> pd.DataFrame:
    out = []
    late, ok = d[~d.set_at_release], d[d.set_at_release]
    out.append(fisher_row("shot to the short side", late.shot_short_side, ok.shot_short_side))
    out.append(fisher_row("shot to the short side, on net only", late[late.on_net].shot_short_side,
                          ok[ok.on_net].shot_short_side))
    sl, so = late[late.sliding], ok[ok.sliding]
    out.append(fisher_row("sliding at release: shot ahead of his slide", ~sl.shot_behind_slide, ~so.shot_behind_slide))

    m = d.dropna(subset=["head_before_push_s"]).assign(
        set=lambda x: x.set_at_release.astype(int), head_first=lambda x: (x.head_before_push_s > 0).astype(int),
        angle=lambda x: x.pass_angle_change_deg.abs(), late=lambda x: 1 - x.set_at_release.astype(int))
    fit = smf.logit("set ~ head_first + release_t + angle", m).fit(disp=0)
    out.append({"test": "set in time: head turns before the push (logit, with release_t and pass angle)",
                "groups": "head first vs push first", "coef": fit.params["head_first"], "p": fit.pvalues["head_first"],
                "a_k": int(m[m.head_first == 1].set.sum()), "a_n": int(m.head_first.sum()),
                "b_k": int(m[m.head_first == 0].set.sum()), "b_n": int((1 - m.head_first).sum())})
    fit = smf.logit("short ~ late + angle_offset_short_ft", d.assign(
        short=d.shot_short_side.astype(int), late=(~d.set_at_release).astype(int))).fit(disp=0)
    out.append({"test": "short-side shot: late, with his hip offset from the puck line (logit)",
                "groups": "late vs set", "coef": fit.params["late"], "p": fit.pvalues["late"]})
    return pd.DataFrame(out)


def app_json(d: pd.DataFrame, t: pd.DataFrame, path=None) -> None:
    path = path or APP_DATA / "eyes_and_slide.json"
    med = lambda c: round(float(d[c].median()), 2)
    tt = t.set_index("test")
    short = tt.loc["shot to the short side"]
    on_net = tt.loc["shot to the short side, on net only"]
    head = tt.loc["set in time: head turns before the push (logit, with release_t and pass angle)"]
    sliding = d[d.sliding]
    out = {
        "n": int(len(d)),
        "head_on_s": med("head_on_shooter_s"),
        "puck_arrives_s": med("puck_arrives_s"),
        "puck_off_deg": round(float(d.puck_off_shooter_deg.median())),
        "head_first_n": int((d.head_on_shooter_s < d.puck_arrives_s).sum()),
        "head_before_push_s": med("head_before_push_s"),
        "head_before_push_n": int((d.head_before_push_s > 0).sum()),
        "push_n": int(d.head_before_push_s.notna().sum()),
        "head_before_shoulders_s": med("head_before_shoulders_s"),
        "head_off_release_deg": round(float(d.head_off_shooter_release_deg.median())),
        "set_rate_head_first": round(100 * float(head.a_k / head.a_n)),
        "set_rate_push_first": round(100 * float(head.b_k / head.b_n)),
        "p_head_first": round(float(head.p), 2),
        "sliding_n": int(len(sliding)), "sliding_to_short_n": int(sliding.slide_to_short_side.sum()),
        "behind_n": int(sliding.shot_behind_slide.sum()),
        "short_late": [int(short.a_k), int(short.a_n)], "short_set": [int(short.b_k), int(short.b_n)],
        "p_short": round(float(short.p), 3),
        "short_late_on_net": [int(on_net.a_k), int(on_net.a_n)], "short_set_on_net": [int(on_net.b_k), int(on_net.b_n)],
        "p_short_on_net": round(float(on_net.p), 2),
        "p_short_adjusted": round(float(tt.loc["short-side shot: late, with his hip offset from the puck line (logit)"].p), 2),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, separators=(",", ":")))


def main() -> None:
    d = build()
    d.round(4).to_csv(DERIVED / "eyes_and_slide.csv", index=False)
    t = tests(d)
    t.round(4).to_csv(METHODS / "eyes_and_slide_tests.csv", index=False)
    app_json(d, t)
    pd.set_option("display.width", 200)
    print(d.describe().round(3).T)
    print(t.round(3).to_string(index=False))
    print((APP_DATA / "eyes_and_slide.json").read_text())


if __name__ == "__main__":
    main()
