"""Beat the Pass report: per-shot master table, hot spots v2, reliability and the tests behind the coach findings.

Needs the outputs of viewshed.py, reachability.py and readiness.py in data/derived.
Run: ``PYTHONPATH=src python -m creasegis.coach_report``

Writes
  data/derived/shot_report.csv            one row per detected shot (see shot_report_columns.md)
  data/derived/hotspots_v2.csv            Gi* on Positioning Gap, lateness and Shot Threat
  reports/methods/positioning_reliability.csv
  reports/methods/finding_tests.csv
and the four figures in coach_figures.py.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from esda.getisord import G_Local
from libpysal.weights import KNN
from scipy import stats

from . import beat_the_pass as btp
from .events import detect_all
from .hotspots import K, PERMUTATIONS, SEED, nonneg
from .load import REPO_ROOT, load_all
from .positioning import NET_IN2, compute_gap, crease_top_depth, release_inputs
from .quality import clean_mask
from .tracks import goalie_tracks
from .viewshed import CFG, _shot_context

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
N_BOOT = 500
N_PERM = 5000
WIDE_PASS_FT = 15.0     # pass travels at least this far across (y) from the corner
LATE_CAP_S = 0.5        # set longer than this before release counts the same for the lateness map
RNG = np.random.default_rng(2027)

HOT_METRICS = {
    "gap_in2": "Where he gives away the most net",
    "late_s": "Where the pass beats him",
    "shot_threat": "Where the most dangerous looks come from",
}


def rink_zone(distance_ft: pd.Series, release_y: pd.Series) -> pd.Series:
    """Coach zones: inner slot (inside 26 ft, |y| < 10), wide (inside 26 ft), outer (26 ft and out)."""
    return pd.Series(np.where(distance_ft >= 26, "outer",
                              np.where(release_y.abs() < 10, "inner slot", "wide")), index=distance_ft.index)


def load_inputs():
    shots, frames, joints = load_all()
    events = detect_all(frames)
    tracks = goalie_tracks(joints, clean_mask(joints), frames)
    inp = release_inputs(joints, frames, events, tracks)
    return shots, frames, events, tracks, inp


def build_report(shots, frames, events, tracks, inp) -> pd.DataFrame:
    """Merge positioning, timing, threat and the earlier modules into one row per shot."""
    ctx = _shot_context(events)
    gap = compute_gap(inp, ctx, "own_norm", quadrants=True)
    reach = pd.read_csv(DERIVED / "reachability.csv").set_index("shot_id")
    timing = btp.shot_timing(frames, events, tracks, reach.arrival_time_s)
    ready = pd.read_csv(DERIVED / "readiness.csv")[["shot_id", "readiness"]]

    r = ctx[["shot_id", "release_frame", "release_t", "release_x", "release_y", "speed_fps", "on_net",
             "goal_y", "goal_z", "shot_distance_ft", "shot_angle_deg", "shooter_side"]]
    r = r.merge(shots[["shot_id", "shot_seq"]], on="shot_id")
    r["goalie_side"] = np.where(r.shooter_side == "right", "glove", "blocker")
    r["rink_zone"] = rink_zone(r.shot_distance_ft, r.release_y)
    r = r.merge(gap, on="shot_id").merge(timing, on="shot_id")
    r = r.merge(reach[["arrival_time_s", "reaction_margin_s", "saving_part"]], left_on="shot_id", right_index=True)
    r = r.merge(ready, on="shot_id")

    hip_speed = {s: tracks[s].hip_speed.ffill()[f] for s, f in zip(events.shot_id, events.release_frame)}
    r["hip_speed_release_fps"] = r.shot_id.map(hip_speed)
    r["not_set_reason"] = np.select(
        [r.set_at_release, r.hip_speed_release_fps >= btp.SET_SPEED], ["set", "still moving"], "off angle")
    r["wide_pass"] = r.pass_lateral_ft >= WIDE_PASS_FT
    r["required_move_ft"] = r.shot_id.map(btp.required_move_ft(events, inp))
    r["shot_threat"] = btp.shot_threat(r.arrival_time_s, r.required_move_ft, r.pass_angle_change_deg)
    r["late_s"] = -r.btp_margin_s.clip(upper=LATE_CAP_S)
    top = {x.shot_id: crease_top_depth(x.pose, x.puck_xy, x.facing) for x in inp.itertuples()}
    r["crease_top_ft"] = r.shot_id.map(top)
    view = pd.read_csv(DERIVED / "viewshed_release.csv")[["shot_id", "target_exposed"]]
    return r.merge(view, on="shot_id").sort_values("shot_seq").reset_index(drop=True)


def hot_spots(r: pd.DataFrame) -> pd.DataFrame:
    """Getis-Ord Gi* (same weights as hotspots.py) on the goalie-specific metrics."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        w = KNN.from_array(r[["release_x", "release_y"]].to_numpy(), k=K)
        w.transform = "r"
        out = r[["shot_id", "release_x", "release_y", "shooter_side", "rink_zone", *HOT_METRICS]].copy()
        for col in HOT_METRICS:
            g = G_Local(nonneg(r[col]), w, star=True, permutations=PERMUTATIONS, seed=SEED)
            out[f"{col}_gi_z"], out[f"{col}_gi_p"] = g.Zs, g.p_sim
            out[f"{col}_cluster"] = np.select([(g.p_sim < 0.05) & (g.Zs > 0), (g.p_sim < 0.05) & (g.Zs < 0)],
                                              ["hot", "cold"], "ns")
    return out


def boot_mean_ci(x) -> tuple[float, float]:
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    means = [x[RNG.integers(0, len(x), len(x))].mean() for _ in range(N_BOOT)]
    return tuple(np.percentile(means, [2.5, 97.5]))


def compare(x, in_group, label: str, measure: str) -> dict:
    """Mean difference (group - rest) with a bootstrap CI and a two-sided permutation p."""
    x, g = np.asarray(x, dtype=float), np.asarray(in_group, dtype=bool)
    diff = x[g].mean() - x[~g].mean()
    perm = np.array([(lambda p: x[p].mean() - x[~p].mean())(RNG.permutation(g)) for _ in range(N_PERM)])
    boots = []
    for _ in range(N_BOOT):
        a, b = x[g][RNG.integers(0, g.sum(), g.sum())], x[~g][RNG.integers(0, (~g).sum(), (~g).sum())]
        boots.append(a.mean() - b.mean())
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"finding": label, "measure": measure, "n_group": int(g.sum()), "n_rest": int((~g).sum()),
            "mean_group": x[g].mean(), "mean_rest": x[~g].mean(), "diff": diff, "ci_low": lo, "ci_high": hi,
            "p": (np.sum(np.abs(perm) >= abs(diff)) + 1) / (N_PERM + 1)}


def coef_row(fit, term: str, label: str, measure: str, n: int) -> dict:
    lo, hi = fit.conf_int().loc[term]
    return {"finding": label, "measure": measure, "n_group": n, "diff": fit.params[term],
            "ci_low": lo, "ci_high": hi, "p": fit.pvalues[term]}


def finding_tests(r: pd.DataFrame) -> pd.DataFrame:
    """Every number quoted in reports/coach_findings.md."""
    rows = []
    f1 = "1. Long pass into the slot"
    for c in ["set_at_release", "set_before_reception", "btp_margin_s", "gap_angle_pct"]:
        rows.append(compare(r[c], r.wide_pass, f1, f"{c}: pass >= {WIDE_PASS_FT:.0f} ft across vs shorter"))
    for ot in [True, False]:
        sub = r[r.one_timer == ot]
        rows.append(compare(sub.set_at_release, sub.wide_pass, f1,
                            f"set_at_release, wide vs short, {'one-timers' if ot else 'catch-and-shoot'} only"))
    fit = smf.ols("btp_margin_s ~ pass_lateral_ft + one_timer", r.assign(one_timer=r.one_timer.astype(float))
                  ).fit(cov_type="HC3")
    rows.append(coef_row(fit, "pass_lateral_ft", f1, "btp_margin_s per ft of pass width (OLS, one-timer held fixed)", len(r)))
    for c in ["pass_lateral_ft", "pass_angle_change_deg"]:
        rho, p = stats.spearmanr(r[c], r.btp_margin_s)
        rows.append({"finding": f1, "measure": f"Spearman: {c} vs btp_margin_s", "n_group": len(r), "diff": rho, "p": p})

    f2 = "2. Angle is where the net goes"
    for c in ["gap_in2", "gap_angle_pct", "gap_depth_pct"]:
        lo, hi = boot_mean_ci(r[c])
        rows.append({"finding": f2, "measure": f"session mean {c}", "n_group": len(r),
                     "mean_group": r[c].mean(), "ci_low": lo, "ci_high": hi})
    bands = pd.cut(r.angle_off_deg, [0, 0.5, 1, 2, 90], labels=["<0.5", "0.5-1", "1-2", ">2"])
    for b, sub in r.groupby(bands, observed=True):
        rows.append({"finding": f2, "measure": f"median angle part (in2), {b} deg off the line",
                     "n_group": len(sub), "mean_group": sub.gap_angle_pct.median() / 100 * NET_IN2})
    rho, p = stats.spearmanr(r.angle_off_deg, r.gap_angle_pct)
    rows.append({"finding": f2, "measure": "Spearman: degrees off the line vs angle part", "n_group": len(r),
                 "diff": rho, "p": p})
    given = r.gap_angle_pct.clip(lower=0)
    big = r.angle_off_deg > 1
    rows.append({"finding": f2, "measure": "share of angle net given away that comes from reps > 1 deg off",
                 "n_group": int(big.sum()), "mean_group": given[big].sum() / given.sum()})
    hip_dist = np.median(r.shot_distance_ft - r.depth_line_ft)
    rows.append({"finding": f2, "measure": "inches of hip offset per 1 deg, median shooter-to-hips distance",
                 "n_group": len(r), "mean_group": 12 * hip_dist * np.tan(np.radians(1))})
    rows.append({"finding": f2, "measure": "depth short of crease top (ft), mean", "n_group": len(r),
                 "mean_group": (r.crease_top_ft - r.depth_line_ft).mean()})

    f3 = "3. Glove side: slides past the angle"
    glove = r.goalie_side == "glove"
    for c in ["gap_angle_pct", "angle_offset_short_ft", "gap_near_low_in2", "gap_near_high_in2", "gap_in2"]:
        rows.append(compare(r[c], glove, f3, f"{c}: glove side vs blocker side"))
    fit = smf.ols("gap_angle_pct ~ glove + wide_pass + one_timer",
                  r.assign(glove=glove.astype(float), wide_pass=r.wide_pass.astype(float),
                           one_timer=r.one_timer.astype(float))).fit(cov_type="HC3")
    rows.append(coef_row(fit, "glove", f3, "gap_angle_pct, glove side (OLS, pass width and one-timer held fixed)", len(r)))
    fit = smf.ols("depth_line_ft ~ shot_distance_ft + shot_angle_deg + glove", r.assign(glove=glove.astype(float))
                  ).fit(cov_type="HC3")
    rows.append(coef_row(fit, "glove", f3, "depth_line_ft, glove side (OLS, distance and angle held fixed)", len(r)))
    rows.append(compare(r.gap_depth_pct, ~glove, f3, "gap_depth_pct: blocker side vs glove side"))

    f4 = "4. What being late costs"
    on = r[r.on_net]
    tab = pd.crosstab(on.set_at_release, on.target_exposed)
    rows.append({"finding": f4, "measure": "on-net shots aimed at open net: not set vs set (Fisher)",
                 "n_group": int((~on.set_at_release).sum()), "n_rest": int(on.set_at_release.sum()),
                 "mean_group": on.loc[~on.set_at_release, "target_exposed"].mean(),
                 "mean_rest": on.loc[on.set_at_release, "target_exposed"].mean(),
                 "p": stats.fisher_exact(tab)[1]})
    rows.append(compare(r.gap_in2, ~r.set_at_release, f4, "gap_in2: not set vs set at release"))
    rows.append(compare(on.reaction_margin_s, ~on.set_at_release, f4, "reaction_margin_s (on net): not set vs set"))

    inside = -r.square_off_deg * np.sign(r.release_y)
    rows.append({"finding": "Checked", "measure": "shoulders point inside the shooter (toward the middle): share of reps, median deg",
                 "n_group": len(r), "mean_group": (inside > 0).mean(), "diff": inside.median()})

    f5 = "5. Watch: more than one push"
    rows.append(compare(r.btp_margin_s, r.n_pushes >= 2, f5, "btp_margin_s: 2+ pushes vs one or none"))
    rows.append(compare(r.set_at_release, r.n_pushes >= 2, f5, "set_at_release: 2+ pushes vs one or none"))

    ft = "Shot Threat check"
    for lab, sub in [("all shots", r), ("on-net shots", on)]:
        rho, p = stats.spearmanr(sub.shot_threat, sub.reaction_margin_s)
        rows.append({"finding": ft, "measure": f"Spearman Shot Threat vs Reaction Margin, {lab}",
                     "n_group": len(sub), "diff": rho, "p": p})
    return pd.DataFrame(rows)


def reliability(r, inp, frames, events, tracks) -> pd.DataFrame:
    """Bootstrap CIs, sensitivity of the gap and of the BTP margin, odd/even split."""
    rows = []
    for c in ["gap_pct", "gap_in2", "gap_angle_pct", "gap_depth_pct", "angle_off_deg",
              "btp_margin_s", "set_at_release", "move_efficiency", "pass_time_s"]:
        lo, hi = boot_mean_ci(r[c])
        rows.append({"check": "bootstrap session mean", "variant": c, "value": r[c].mean(), "ci_low": lo, "ci_high": hi})

    ctx = _shot_context(events)
    base = r.set_index("shot_id")
    variants = {"depth rule: crease_top": ("crease_top", CFG), "depth rule: none": ("none", CFG)}
    for s in (0.8, 1.2):
        variants[f"all radii x{s}"] = ("own_norm", {k: v * s if k.endswith("radius") else v for k, v in CFG.items()})
    for name, (rule, cfg) in variants.items():
        g = compute_gap(inp, ctx, rule, cfg).set_index("shot_id").loc[base.index]
        rows.append({"check": "gap sensitivity", "variant": name, "value": g.gap_pct.mean(),
                     "angle_part": g.gap_angle_pct.mean(), "depth_part": g.gap_depth_pct.mean(),
                     "spearman_gap": stats.spearmanr(base.gap_pct, g.gap_pct)[0],
                     "spearman_angle_part": stats.spearmanr(base.gap_angle_pct, g.gap_angle_pct)[0]})

    arrival = base.arrival_time_s
    for name, (sp, ang) in {"set speed 2.5 ft/s": (2.5, btp.ANGLE_TOL), "set speed 3.5 ft/s": (3.5, btp.ANGLE_TOL),
                            "angle tol 0.75 deg": (btp.SET_SPEED, 0.75), "angle tol 1.5 deg": (btp.SET_SPEED, 1.5)}.items():
        t = btp.shot_timing(frames, events, tracks, arrival, sp, ang).set_index("shot_id").loc[base.index]
        wide = base.wide_pass.to_numpy()
        on = base.on_net.to_numpy() & t.set_at_release.to_numpy()
        off = base.on_net.to_numpy() & ~t.set_at_release.to_numpy()
        rows.append({"check": "BTP sensitivity", "variant": name, "value": t.set_at_release.mean(),
                     "spearman_margin": stats.spearmanr(base.btp_margin_s, t.btp_margin_s)[0],
                     "wide_pass_effect": t.set_at_release[wide].mean() - t.set_at_release[~wide].mean(),
                     "rm_late_minus_set": base.reaction_margin_s[off].mean() - base.reaction_margin_s[on].mean()})

    odd = r.shot_seq % 2 == 1
    for c in ["btp_margin_s", "set_at_release", "gap_pct", "gap_angle_pct"]:
        rows.append({"check": "odd/even split", "variant": c, "value": r.loc[odd, c].mean(),
                     "value_even": r.loc[~odd, c].mean(), "p": stats.ttest_ind(r.loc[odd, c], r.loc[~odd, c]).pvalue})
    for half, m in [("odd", odd), ("even", ~odd)]:
        h = r[m]
        rows.append({"check": "odd/even split", "variant": f"wide-pass effect on set_at_release, {half} shots",
                     "value": h.set_at_release[h.wide_pass].mean() - h.set_at_release[~h.wide_pass].mean()})
        rows.append({"check": "odd/even split", "variant": f"glove-side effect on gap_angle_pct, {half} shots",
                     "value": h.gap_angle_pct[h.goalie_side == "glove"].mean()
                     - h.gap_angle_pct[h.goalie_side == "blocker"].mean()})
    pairs = r.iloc[: len(r) // 2 * 2]
    a, b = pairs.btp_margin_s.to_numpy()[0::2], pairs.btp_margin_s.to_numpy()[1::2]
    same = pairs.shooter_side.to_numpy()[0::2] == pairs.shooter_side.to_numpy()[1::2]
    rho, p = stats.spearmanr(a[same], b[same])
    rows.append({"check": "odd/even split", "variant": "btp_margin_s, each odd shot vs the next even shot (Spearman)",
                 "value": rho, "p": p})
    return pd.DataFrame(rows)


def tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Round floats by unit so the CSVs stay readable."""
    out = df.copy()
    for c in out.select_dtypes("float").columns:
        if c.endswith("_in2"):
            out[c] = out[c].round(0)
        elif c.endswith("_fps") or c in ("readiness", "shot_threat"):
            out[c] = out[c].round(1)
        elif c.endswith(("_s", "_p", "_deg", "_ft")) or c in ("p", "move_efficiency", "release_t"):
            out[c] = out[c].round(3)   # enough precision that thresholds (e.g. > 1 deg) match the analysis
        else:
            out[c] = out[c].round(2)
    return out


REPORT_COLUMNS = [
    "shot_id", "shot_seq", "release_frame", "release_t", "release_x", "release_y", "shooter_side", "goalie_side",
    "rink_zone", "shot_distance_ft", "shot_angle_deg", "speed_fps", "on_net", "goal_y", "goal_z",
    "exposed_actual_pct", "exposed_ideal_pct", "gap_pct", "gap_in2", "gap_angle_pct",
    "gap_depth_pct", "gap_near_low_in2", "gap_near_high_in2", "gap_far_low_in2", "gap_far_high_in2",
    "angle_off_deg", "angle_offset_short_ft", "square_off_deg", "depth_line_ft", "ideal_depth_ft",
    "depth_error_ft", "crease_top_ft",
    "pass_t_s", "pass_time_s", "hold_time_s", "one_timer", "pass_lateral_ft", "wide_pass", "pass_angle_change_deg",
    "set_t_s", "btp_margin_s", "set_at_release", "set_before_reception", "not_set_reason", "hip_speed_release_fps",
    "hip_path_ft", "hip_straight_ft", "move_efficiency", "n_pushes", "move_pattern", "first_push_s",
    "peak_hip_speed_fps", "arrival_time_s", "required_move_ft", "shot_threat", "reaction_margin_s",
    "saving_part", "readiness", "target_exposed", "gap_in2_cluster", "late_s_cluster", "shot_threat_cluster",
]


def main() -> None:
    shots, frames, events, tracks, inp = load_inputs()
    r = build_report(shots, frames, events, tracks, inp)
    hs = hot_spots(r)
    r = r.merge(hs[["shot_id"] + [f"{c}_cluster" for c in HOT_METRICS]], on="shot_id")

    tests = finding_tests(r)
    rel = reliability(r, inp, frames, events, tracks)
    tidy(r[REPORT_COLUMNS]).to_csv(DERIVED / "shot_report.csv", index=False)
    tidy(hs).to_csv(DERIVED / "hotspots_v2.csv", index=False)
    tests.round(4).to_csv(METHODS / "finding_tests.csv", index=False)
    rel.round(4).to_csv(METHODS / "positioning_reliability.csv", index=False)

    from .coach_figures import draw_all
    draw_all(r, hs, inp)

    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 20)
    pd.set_option("display.max_colwidth", 70)
    print(tests.round(3).to_string(index=False))
    print(rel.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
