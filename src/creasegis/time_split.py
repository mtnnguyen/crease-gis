"""Time-split check: do the findings from early in the practice hold later on?

The practice ran as one block of glove-side shots (shots 1-41) and then one
block of blocker-side shots (42-81), so a plain first-half / second-half split
would compare the two sides, not early and late. Instead each side's block is
split in time: "early" is the first half of the glove block plus the first
half of the blocker block, "late" is the rest. Both halves then hold both sides.

Tests and their expected directions were fixed before running this, using the
same measures as reports/coach_findings.md:

  1  set_at_release, passes >= 15 ft across minus shorter         expect < 0
  2a hip offset toward the short post (in), sides weighted equally expect < 0
  2b of reps > 1 deg off the line, share past it to the far post   expect > 0.5
  3  depth_line_ft, glove minus blocker, distance and angle fixed  expect > 0
  4  gap_in2, still sliding minus set at release                  expect > 0
  5  expected ready fitted on early shots, scored on late ones    AUC > 0.5

A finding counts as holding when the late half shows the expected direction
with a one-sided p below 0.05. Permutation tests shuffle labels within each
side, so the side mix never changes. The early half is reported alongside.

Outputs: reports/methods/time_split.csv
Run: PYTHONPATH=src python -m creasegis.time_split
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from .expected_ready import FEATURES, Model, auc, build_inputs
from .load import REPO_ROOT

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
N_PERM = 5000
RNG = np.random.default_rng(2027)
WIDE_FT = 15.0


def label_halves(r: pd.DataFrame) -> pd.Series:
    half = pd.Series("late", index=r.index)
    for _, g in r.sort_values("shot_seq").groupby("goalie_side"):
        half[g.index[: len(g) // 2]] = "early"
    return half


def as_bool(s: pd.Series) -> np.ndarray:
    return s.astype(str).str.lower().eq("true").to_numpy()


def shuffled_within_side(labels: np.ndarray, side: np.ndarray) -> np.ndarray:
    out = labels.copy()
    for s in np.unique(side):
        idx = np.flatnonzero(side == s)
        out[idx] = RNG.permutation(labels[idx])
    return out


def diff_test(x: np.ndarray, group: np.ndarray, side: np.ndarray, sign: int) -> tuple[float, float]:
    """Mean(group) - mean(rest), with a one-sided permutation p in the expected direction."""
    stat = x[group].mean() - x[~group].mean()
    null = np.empty(N_PERM)
    for k in range(N_PERM):
        g = shuffled_within_side(group, side)
        null[k] = x[g].mean() - x[~g].mean()
    p = (np.sum(sign * null >= sign * stat) + 1) / (N_PERM + 1)
    return stat, p


def overslide(h: pd.DataFrame) -> tuple[float, float]:
    """Side-weighted mean hip offset in inches, one-sided sign-flip p for < 0."""
    x = 12 * h.angle_offset_short_ft.to_numpy()
    side = h.goalie_side.to_numpy()
    sides = np.unique(side)
    stat = np.mean([x[side == s].mean() for s in sides])
    null = np.empty(N_PERM)
    for k in range(N_PERM):
        flipped = x * RNG.choice([-1, 1], len(x))
        null[k] = np.mean([flipped[side == s].mean() for s in sides])
    return stat, (np.sum(null <= stat) + 1) / (N_PERM + 1)


def far_share(h: pd.DataFrame) -> tuple[float, float, int, int]:
    from scipy.stats import binomtest

    off = h[h.angle_off_deg > 1]
    k = int((off.angle_offset_short_ft < 0).sum())
    n = len(off)
    p = binomtest(k, n, 0.5, alternative="greater").pvalue if n else np.nan
    return (k / n if n else np.nan), p, k, n


def depth_test(h: pd.DataFrame) -> tuple[float, float]:
    d = h.assign(glove=(h.goalie_side == "glove").astype(float))
    fit = smf.ols("depth_line_ft ~ shot_distance_ft + shot_angle_deg + glove", d).fit(cov_type="HC3")
    b = fit.params["glove"]
    p_two = fit.pvalues["glove"]
    return b, (p_two / 2 if b > 0 else 1 - p_two / 2)


def run(r: pd.DataFrame) -> pd.DataFrame:
    rows = []
    r = r.copy()
    r["half"] = label_halves(r)
    for name in ("early", "late"):
        h = r[r.half == name].reset_index(drop=True)
        side = h.goalie_side.to_numpy()
        set_ = as_bool(h.set_at_release).astype(float)

        wide = h.pass_lateral_ft.to_numpy() >= WIDE_FT
        est, p = diff_test(set_, wide, side, -1)
        rows.append({"half": name, "test": "1 set at release: long minus short passes", "estimate": est, "p_one_sided": p,
                     "n": len(h), "detail": f"long {set_[wide].mean():.0%} of {wide.sum()}, short {set_[~wide].mean():.0%} of {(~wide).sum()}"})

        est, p = overslide(h)
        rows.append({"half": name, "test": "2a hip offset toward short post (in), sides weighted equally", "estimate": est,
                     "p_one_sided": p, "n": len(h), "detail": "negative = past the line toward the far post"})
        share, p, k, n = far_share(h)
        rows.append({"half": name, "test": "2b reps >1 deg off that went past to the far post", "estimate": share,
                     "p_one_sided": p, "n": n, "detail": f"{k} of {n}"})

        est, p = depth_test(h)
        rows.append({"half": name, "test": "3 depth, glove minus blocker side (ft), distance and angle fixed", "estimate": est,
                     "p_one_sided": p, "n": len(h), "detail": f"{12 * est:.1f} in deeper on the blocker side"})

        sliding = (h.not_set_reason == "still moving").to_numpy()
        keep = sliding | (set_ == 1)
        est, p = diff_test(h.gap_in2.to_numpy()[keep], sliding[keep], side[keep], 1)
        rows.append({"half": name, "test": "4 net given away (in2): still sliding minus set", "estimate": est, "p_one_sided": p,
                     "n": int(keep.sum()), "detail": f"{sliding.sum()} still sliding, {int((set_ == 1).sum())} set"})

    # 5: expected ready, fitted on the early shots only
    x = build_inputs(r).merge(r[["shot_id", "half", "goalie_side"]], on="shot_id")
    tr, te = x[x.half == "early"], x[x.half == "late"]
    m = Model(tr[FEATURES].to_numpy(float), tr.set.to_numpy(float))
    p_te = m.predict(te[FEATURES].to_numpy(float))
    y = te.set.to_numpy(float)
    a = auc(y, p_te)
    null = np.array([auc(shuffled_within_side(y, te.goalie_side.to_numpy()), p_te) for _ in range(N_PERM)])
    base = np.full(len(y), tr.set.mean())
    rows.append({"half": "late", "test": "5 expected ready fitted on early shots: AUC on late shots", "estimate": a,
                 "p_one_sided": (np.sum(null >= a) + 1) / (N_PERM + 1), "n": len(y),
                 "detail": f"Brier {np.mean((p_te - y) ** 2):.3f} vs {np.mean((base - y) ** 2):.3f} for the early base rate"})
    return pd.DataFrame(rows)


EXPECT = {"1": -1, "2a": -1, "2b": 1, "3": 1, "4": 1, "5": 1}
NULL_VALUE = {"2b": 0.5, "5": 0.5}


def verdict(df: pd.DataFrame) -> pd.DataFrame:
    key = df.test.str.split(" ").str[0]
    sign = key.map(EXPECT)
    centre = key.map(NULL_VALUE).fillna(0.0)
    right_way = np.sign(df.estimate - centre) == sign
    df["holds"] = np.where(df.half == "late", np.where(right_way & (df.p_one_sided < 0.05), "yes",
                                                     np.where(right_way, "same direction, not significant", "no")), "")
    return df


def main() -> None:
    r = pd.read_csv(DERIVED / "shot_report.csv")
    out = verdict(run(r))
    out.round(4).to_csv(METHODS / "time_split.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_colwidth", 70):
        print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
