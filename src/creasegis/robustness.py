"""Checks raised in an independent review of the findings.

Usage:  python -m creasegis.robustness      (after coach_report)
Writes reports/methods/robustness.csv, one row per check.

Covers the shot-line validation, the confounds behind findings 1 and 4, a
lateness comparison that doesn't depend on the angle rule, depth against a
fixed standard, the over-slide under a possible tracking offset, Gi* with FDR
correction, split-half and release-frame stability of net given away, and
whether the ideal spot was reachable in time.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.multitest import multipletests

from .events import detect_all
from .load import REPO_ROOT, joint_array, load_all
from .positioning import CFG, FIXES, J, NET_IN2, compute_gap, place, release_inputs
from .quality import clean_mask
from .tracks import goalie_tracks
from .viewshed import clean_joints

DERIVED = REPO_ROOT / "data" / "derived"
OUT = REPO_ROOT / "reports" / "methods" / "robustness.csv"
rng = np.random.default_rng(207)
rows: list[dict] = []


def add(check, value, lo=None, hi=None, p=None, n=None, note=""):
    rows.append({"check": check, "value": value, "ci_low": lo, "ci_high": hi, "p": p, "n": n, "note": note})


def perm_p(a, b, n=10000) -> float:
    """Two-sided permutation p-value for a difference in means."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    pooled, obs = np.concatenate([a, b]), abs(a.mean() - b.mean())
    hits = sum(abs((s := rng.permutation(pooled))[:len(a)].mean() - s[len(a):].mean()) >= obs for _ in range(n))
    return (hits + 1) / (n + 1)


def ols(formula, data, term):
    fit = smf.ols(formula, data).fit(cov_type="HC3")
    lo, hi = fit.conf_int().loc[term]
    return fit.params[term], lo, hi, fit.pvalues[term]


def shot_line_validation(frames, events):
    """First puck sighting near the net (84 < x < 89.5 ft, still heading in) against the fitted line."""
    err = []
    for r in events.itertuples(index=False):
        g = frames[(frames.shot_id == r.shot_id) & (frames.t > r.release_t) & (frames.t < r.goal_t + 0.05)
                   & frames.puck_x.between(84, 89.5) & (frames.puck_vx > 20)]
        if g.empty:
            continue
        row = g.iloc[0]
        v, p0 = np.array([r.dir_x, r.dir_y, r.dir_z]), np.array([r.release_x, r.release_y, r.release_z])
        pred = p0 + v * (row.puck_x - p0[0]) / v[0]
        t_pred = r.release_t + (row.puck_x - p0[0]) / (v[0] * r.speed_fps)
        err.append((abs(pred[1] - row.puck_y), abs(pred[2] - row.puck_z), abs(t_pred - row.t)))
    e = np.array(err)
    add("shot line: median |error| across the ice (ft)", np.median(e[:, 0]), n=len(e))
    add("shot line: median |error| in height (ft)", np.median(e[:, 1]), n=len(e))
    add("shot line: median |timing error| (s)", np.median(e[:, 2]), n=len(e))


def main() -> None:
    d = pd.read_csv(DERIVED / "shot_report.csv")
    shots, frames, joints = load_all()
    events = detect_all(frames)
    shot_line_validation(frames, events)

    late, on = ~d.set_at_release.astype(bool), d.on_net.astype(bool)
    d["late"] = late.astype(int)
    wide = d.wide_pass.astype(bool)
    setr = d.set_at_release.astype(bool)

    # Finding 4: is the reaction-time gap just shot distance?
    o = d[on]
    add("on net: puck travel time, late minus set (s)", o.arrival_time_s[o.late == 1].mean() - o.arrival_time_s[o.late == 0].mean(),
        p=perm_p(o.arrival_time_s[o.late == 1], o.arrival_time_s[o.late == 0]), n=len(o))
    b, lo, hi, p = ols("reaction_margin_s ~ late + arrival_time_s", o, "late")
    add("on net: Reaction Margin late effect, travel time held fixed (s)", b, lo, hi, p, len(o))
    b, lo, hi, p = ols("reaction_margin_s ~ late + shot_distance_ft + speed_fps", o, "late")
    add("on net: Reaction Margin late effect, distance and speed held fixed (s)", b, lo, hi, p, len(o))

    # Cost of lateness without the angle rule: still moving (speed only) vs set.
    sm, st = d.gap_in2[d.not_set_reason == "still moving"], d.gap_in2[setr]
    add("net given away, still moving (in2)", sm.mean(), n=len(sm))
    add("net given away, set (in2)", st.mean(), n=len(st))
    add("net given away, still moving minus set (in2)", sm.mean() - st.mean(), p=perm_p(sm, st), n=len(sm) + len(st))

    # Finding 1: pass width, shot distance and side.
    for f, name in [("btp_margin_s ~ pass_lateral_ft + one_timer", "BTP margin per ft of pass width"),
                    ("btp_margin_s ~ pass_lateral_ft + one_timer + shot_distance_ft", "BTP margin per ft, shot distance held fixed")]:
        b, lo, hi, p = ols(f, d, "pass_lateral_ft")
        add(f"{name} (s)", b, lo, hi, p, len(d))
    add("long passes ending in the inner slot", (wide & (d.rink_zone == "inner slot")).sum(), n=int(wide.sum()))
    add("shorter passes ending in the inner slot", (~wide & (d.rink_zone == "inner slot")).sum(), n=int((~wide).sum()))
    for side in ("glove", "blocker"):
        s = d.goalie_side == side
        tab = [[(setr & wide & s).sum(), (~setr & wide & s).sum()], [(setr & ~wide & s).sum(), (~setr & ~wide & s).sum()]]
        add(f"{side} side: set rate, long passes", setr[wide & s].mean(), n=int((wide & s).sum()))
        add(f"{side} side: set rate, shorter passes", setr[~wide & s].mean(), p=stats.fisher_exact(tab)[1], n=int((~wide & s).sum()))
    for cut in range(12, 19):
        w = d.pass_lateral_ft >= cut
        tab = [[(setr & w).sum(), (~setr & w).sum()], [(setr & ~w).sum(), (~setr & ~w).sum()]]
        add(f"set-rate gap, shorter minus long, cut-off {cut} ft (points)", 100 * (setr[~w].mean() - setr[w].mean()),
            p=stats.fisher_exact(tab)[1], n=int(w.sum()))

    # Depth against a fixed standard, not his own average.
    ctx = d[["shot_id", "shot_distance_ft", "shot_angle_deg"]]
    tracks = goalie_tracks(joints, clean_mask(joints), frames)
    inp = release_inputs(joints, frames, events, tracks)
    ct = compute_gap(inp, ctx, "crease_top")
    add("top-of-crease standard: net given away (in2)", ct.gap_in2.mean(), n=len(ct))
    add("top-of-crease standard: angle part (in2)", (ct.gap_angle_pct / 100 * NET_IN2).mean(), n=len(ct))
    add("top-of-crease standard: depth part (in2)", (ct.gap_depth_pct / 100 * NET_IN2).mean(), n=len(ct))

    # Over-slide, both sides weighted equally, and under a common left-right offset.
    far = -d.angle_offset_short_ft * 12
    sides = [far[d.goalie_side == s].to_numpy() for s in ("glove", "blocker")]
    boot = [np.mean([rng.choice(x, len(x)).mean() for x in sides]) for _ in range(4000)]
    add("over-slide past the line, far-post side, sides weighted equally (in)", np.mean([x.mean() for x in sides]),
        np.percentile(boot, 2.5), np.percentile(boot, 97.5), n=len(d))
    add("over-slide on long passes (in)", far[wide].mean(), n=int(wide.sum()))
    add("over-slide on shorter passes (in)", far[~wide].mean(), n=int((~wide).sum()))
    big = d.angle_off_deg > 1
    for side in ("glove", "blocker"):
        s = d.goalie_side == side
        add(f"{side} side: reps >1 deg off that went past toward the far post", int((big & s & (far > 0)).sum()), n=int((big & s).sum()))
    shift = (sides[0].mean() - sides[1].mean()) / 2 / 12                     # ft, common +y offset
    sg = np.sign(d.release_y)
    far_c = -((d.angle_offset_short_ft * sg - shift) * sg)
    ang_c = far_c.abs() * d.angle_off_deg / d.angle_offset_short_ft.abs()
    add("after removing the offset: reps >1 deg off past toward the far post", int(((ang_c > 1) & (far_c > 0)).sum()),
        n=int((ang_c > 1).sum()), note=f"offset {shift * 12:.2f} in")

    # Gi*: esda's p_sim is one-sided; correct the 73 local tests for FDR.
    hs = pd.read_csv(DERIVED / "hotspots_v2.csv")
    for metric in ("late_s", "gap_in2"):
        z, p1 = hs[f"{metric}_gi_z"], hs[f"{metric}_gi_p"]
        for label, p in (("one-sided", p1), ("two-sided", np.minimum(1, 2 * p1))):
            q = multipletests(p, method="fdr_bh")[1]
            add(f"Gi* {metric}: hot spots surviving FDR ({label})", int(((q < 0.05) & (z > 0)).sum()))
            add(f"Gi* {metric}: cold spots surviving FDR ({label})", int(((q < 0.05) & (z < 0)).sum()))

    # Net given away: split halves and release-frame stability.
    odd = d.shot_seq % 2 == 1
    add("net given away, odd shots (in2)", d.gap_in2[odd].mean(), n=int(odd.sum()))
    add("net given away, even shots (in2)", d.gap_in2[~odd].mean(), p=perm_p(d.gap_in2[odd], d.gap_in2[~odd]), n=int((~odd).sum()))
    base = d.set_index("shot_id").gap_in2
    for k in (-2, -1, 1, 2):
        ev = events.copy()
        ev["release_frame"] = ev.release_frame + k
        g = compute_gap(release_inputs(joints, frames, ev, tracks), ctx, "own_norm").set_index("shot_id").gap_in2
        rho = stats.spearmanr(g.loc[base.index], base)[0]
        add(f"net given away at release {k:+d} frame(s): Spearman with release", rho, n=len(base), note=f"mean {g.mean():.0f} in2")

    # Could he have reached the ideal spot? Hip travel from the start of the clip
    # (the pass) to the ghost's hip, over the time to the release, against his top speed.
    cap = pd.read_csv(DERIVED / "capability_curves.csv")
    vmax = float(cap.loc[cap.group == "body", "vmax_fps"].iloc[0])
    ideal = d.set_index("shot_id").ideal_depth_ft
    req = {}
    for r in inp.itertuples(index=False):
        ghost_hip = place(r.pose, r.puck_xy, r.facing, FIXES, ideal[r.shot_id])[J["MID_HIP"], :2]
        hip0 = clean_joints(joint_array(joints, r.shot_id), CFG["glitch_tol"])[0][J["MID_HIP"], :2]
        f = frames[frames.shot_id == r.shot_id]
        t_avail = d.set_index("shot_id").release_t[r.shot_id] - f.t.min()
        req[r.shot_id] = np.linalg.norm(ghost_hip - hip0) / t_avail
    d["required_fps"] = d.shot_id.map(req)
    ok = d.required_fps <= vmax
    add("ideal spot reachable by the release at his top hip speed", ok.mean(), n=len(d), note=f"top speed {vmax:.1f} ft/s")
    add("net given away where the ideal spot was reachable (in2)", d.gap_in2[ok].mean(), n=int(ok.sum()))
    if (~ok).any():
        add("net given away where it was not (in2)", d.gap_in2[~ok].mean(), n=int((~ok).sum()))
    typical = float(cap.loc[cap.group == "body", "v0_fps"].iloc[0])
    add("hip speed the ideal spot needed, median (ft/s)", d.required_fps.median(), n=len(d))
    add("hip speed the ideal spot needed, max (ft/s)", d.required_fps.max(), n=len(d))
    add("ideal spot reachable at his typical hip speed", (d.required_fps <= typical).mean(), n=len(d),
        note=f"typical speed {typical:.1f} ft/s")

    out = pd.DataFrame(rows)
    for c in ("value", "ci_low", "ci_high", "p"):
        out[c] = out[c].astype(float).round(4)
    out.to_csv(OUT, index=False)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_colwidth", 80)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
