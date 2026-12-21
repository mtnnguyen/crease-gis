"""Did he tire, or warm up, over the practice? Pass width held fixed.

fatigue.py already showed that the raw trends over the session come from the
switch in shot side. This check asks the same question of the measures the
entry is built on, and holds pass width fixed, since a run of wide passes late
on would look like fatigue:

  readiness          Set-at-Release score (0-100)
  push               fastest hip speed between pass and release (ft/s)
  set_clock          time from the pass until he is set (s). For reps not set
                     at release this runs past the release and is capped at
                     the puck's arrival, as in btp_margin_s
  set                set at release (0/1, read as a share)
  gap                net given away against his ideal spot (in²)

The practice ran as glove-side shots 1-41, then blocker-side shots 42-81, so
shot order and side are almost the same thing. Every model has a side term, so
the shot-order slope comes from change inside each block. Two models:

  pass width:     y ~ shot order + side + pass width
  same look:      y ~ shot order + side + pass width + shot distance
                      + time from pass to release

The second one is there because the shooters changed the drill late in the
glove block: more shots from further out, with the puck held longer.

Slopes are linear-probability / OLS with HC3 errors, quoted per 40 shots (one
block). p-values are also checked by shuffling shot order within each block
(5,000 times), and Holm-adjusted across the five measures. The bound column is
the one-sided 95% limit in the direction fatigue would push each measure: the
most fatigue the data still allow.

Outputs:
  reports/methods/practice_trend.csv          slopes, intervals, p-values, bounds
  reports/methods/practice_trend_thirds.csv   each block split in thirds
  app/data/practice.json                      rolling averages for the web app

Run: PYTHONPATH=src python -m creasegis.practice_trend   (after coach_report)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import patsy
import statsmodels.formula.api as smf
from statsmodels.stats.multitest import multipletests

from .load import REPO_ROOT

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
APP_DATA = REPO_ROOT / "app" / "data"

PER = 40            # slopes per 40 shots, about one block
N_PERM = 5000
ROLL = 9            # shots in each rolling average for the site
RNG = np.random.default_rng(2027)

# measure: (label, unit, sign of a fatigue effect on shot order)
MEASURES = {
    "readiness": ("Readiness score", "points", -1),
    "push": ("Fastest push", "ft/s", -1),
    "set_clock": ("Time from pass to set", "s", +1),
    "set": ("Set at release", "share", -1),
    "gap": ("Net given away", "in²", +1),
}
MODELS = {
    "pass width": "C(goalie_side) + pass_lateral_ft",
    "same look": "C(goalie_side) + pass_lateral_ft + shot_distance_ft + release_t",
}


def load_inputs() -> pd.DataFrame:
    r = pd.read_csv(DERIVED / "shot_report.csv")
    r["set"] = r.set_at_release.astype(str).str.lower().eq("true").astype(float)
    r["set_clock"] = r.release_t - r.btp_margin_s
    r["push"] = r.peak_hip_speed_fps
    r["gap"] = r.gap_in2
    return r.sort_values("shot_seq").reset_index(drop=True)


def perm_p(formula: str, d: pd.DataFrame) -> float:
    """Two-sided p for the shot-order slope, shuffling order within each block."""
    y, X = patsy.dmatrices(formula, d, return_type="dataframe")
    j = list(X.columns).index("shot_seq")
    side = d.loc[X.index, "goalie_side"].to_numpy()
    X, y = X.to_numpy(), y.to_numpy().ravel()
    b = np.linalg.lstsq(X, y, rcond=None)[0][j]
    blocks = [np.flatnonzero(side == s) for s in np.unique(side)]
    hits = 0
    Xp = X.copy()
    for _ in range(N_PERM):
        for idx in blocks:
            Xp[idx, j] = RNG.permutation(X[idx, j])
        hits += abs(np.linalg.lstsq(Xp, y, rcond=None)[0][j]) >= abs(b) - 1e-12
    return (hits + 1) / (N_PERM + 1)


def slopes(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for model, rhs in MODELS.items():
        for y, (label, unit, sign) in MEASURES.items():
            f = f"{y} ~ shot_seq + {rhs}"
            m = smf.ols(f, data=d).fit(cov_type="HC3")
            lo, hi = m.conf_int(0.05).loc["shot_seq"] * PER
            lo90, hi90 = m.conf_int(0.10).loc["shot_seq"] * PER
            # side-specific slopes
            per_side = {}
            for s, g in d.groupby("goalie_side"):
                ms = smf.ols(f"{y} ~ shot_seq + {rhs.replace('C(goalie_side) + ', '')}", data=g).fit(cov_type="HC3")
                per_side[s] = (PER * ms.params.shot_seq, ms.pvalues.shot_seq)
            rows.append({
                "model": model, "measure": y, "label": label, "unit": unit, "n": int(m.nobs),
                "sd": d[y].std(), "change_per40": PER * m.params.shot_seq, "ci_low": lo, "ci_high": hi,
                "p": m.pvalues.shot_seq, "perm_p": perm_p(f, d),
                "fatigue_bound": hi90 if sign > 0 else lo90,
                "glove_block_per40": per_side["glove"][0], "glove_block_p": per_side["glove"][1],
                "blocker_block_per40": per_side["blocker"][0], "blocker_block_p": per_side["blocker"][1],
            })
    out = pd.DataFrame(rows)
    out["holm_p"] = out.groupby("model").perm_p.transform(lambda p: multipletests(p, method="holm")[1])
    out["change_per40_sd"] = out.change_per40 / out.sd
    return out


def thirds(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d["third"] = d.groupby("goalie_side").shot_seq.transform(
        lambda s: pd.qcut(s.rank(method="first"), 3, labels=["early", "middle", "late"]))
    cols = ["readiness", "push", "set_clock", "set", "gap", "pass_lateral_ft", "shot_distance_ft", "release_t"]
    t = (d.groupby(["goalie_side", "third"], observed=True)
         .agg(shots=("shot_seq", "size"), first_shot=("shot_seq", "min"), last_shot=("shot_seq", "max"),
              **{c: (c, "mean") for c in cols}))
    order = {"glove": 0, "blocker": 1}
    return t.reset_index().sort_values(["goalie_side", "first_shot"], key=lambda s: s.map(order) if s.name == "goalie_side" else s)


def rolling(d: pd.DataFrame) -> list[dict]:
    """Centred rolling means inside each block, so the two sides never mix."""
    out = []
    for side, g in d.groupby("goalie_side", sort=False):
        r = g[["set", "gap", "release_t", "push"]].rolling(ROLL, center=True, min_periods=ROLL - 2).mean()
        for (_, s), (_, v) in zip(g.iterrows(), r.iterrows()):
            if v.isna().any():
                continue   # block edges without enough shots either side
            out.append({"seq": int(s.shot_seq), "side": side, "set": round(v.set, 3), "gap": round(v.gap, 1),
                        "time": round(v.release_t, 3), "push": round(v.push, 2)})
    return sorted(out, key=lambda r: r["seq"])


def export(d: pd.DataFrame, res: pd.DataFrame, th: pd.DataFrame, path=None) -> None:
    path = path or APP_DATA / "practice.json"
    key = res.set_index(["model", "measure"])

    def est(model, y, scale=1.0, dp=2):
        r = key.loc[(model, y)]
        return [round(scale * r.change_per40, dp), round(scale * r.ci_low, dp), round(scale * r.ci_high, dp),
                round(r.perm_p, 3), round(r.holm_p, 3), round(scale * r.fatigue_bound, dp)]

    g = th[th.goalie_side == "glove"].set_index("third")
    payload = {
        "roll": ROLL,
        "blocks": {"glove": [1, 41], "blocker": [42, 81]},
        "shots": [[int(r.shot_seq), r.goalie_side, int(r.set), round(r.gap, 1), round(r.release_t, 2),
                   round(r.shot_distance_ft, 1)] for r in d.itertuples()],
        "rolling": rolling(d),
        # [change per 40 shots, 95% low, 95% high, shuffle p, Holm p, fatigue bound]
        "pass_width": {y: est("pass width", y, 100 if y == "set" else 1, 1 if y in ("set", "gap", "readiness") else 2)
                       for y in MEASURES},
        "same_look": {y: est("same look", y, 100 if y == "set" else 1, 1 if y in ("set", "gap", "readiness") else 2)
                      for y in MEASURES},
        "glove_thirds": {t: {"set": round(100 * g.loc[t, "set"]), "gap": round(g.loc[t, "gap"]),
                             "time": round(g.loc[t, "release_t"], 2), "dist": round(g.loc[t, "shot_distance_ft"], 1),
                             "width": round(g.loc[t, "pass_lateral_ft"], 1), "push": round(g.loc[t, "push"], 1),
                             "shots": int(g.loc[t, "shots"]), "from": int(g.loc[t, "first_shot"]),
                             "to": int(g.loc[t, "last_shot"])}
                         for t in ["early", "middle", "late"]},
    }
    path.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False))


def main() -> None:
    d = load_inputs()
    res = slopes(d)
    th = thirds(d)
    METHODS.mkdir(parents=True, exist_ok=True)
    res.round(4).to_csv(METHODS / "practice_trend.csv", index=False)
    th.round(3).to_csv(METHODS / "practice_trend_thirds.csv", index=False)
    export(d, res, th)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(res[["model", "measure", "change_per40", "ci_low", "ci_high", "p", "perm_p", "holm_p", "fatigue_bound",
               "glove_block_per40", "glove_block_p", "blocker_block_per40", "blocker_block_p"]].round(3).to_string())
    print(th.round(2).to_string())


if __name__ == "__main__":
    main()
