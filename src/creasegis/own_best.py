"""His best rep on a similar pass: every rep against his own reps on the same look.

For each rep, find the reps in this practice where the shooters gave him the
most similar job, using only what the puck did (the shooters' side of the
play, nothing he controls):

  release_x, release_y   where the shot was taken from (ft)
  pass_lateral_ft        how far across the pass travelled (ft)
  puck_clock_s           time from the pass to the shot (s)

Matches come from the same side of the net only (same direction of push, and
the same glove or blocker block). Each feature is scaled by its spread on
that side, and the K nearest reps by straight-line distance are the similar
passes.

His best rep on a similar pass is the one of those K where he was set in time
and gave away the least net. If none of the K was set in time, it is the one
that gave away the least net, and the app says so.

Picking the best of K always flatters the comparison, so the summary tests
compare each rep with the median of its K similar reps instead (his usual on
that look), and ask what differs on the reps where he gave away more:

  head_on_shooter_s      pass to his head pointing at the shooter (s)
  push_start_s           pass to his first push (s)
  peak_hip_speed_fps     hardest push (ft/s)
  distance_to_spot_ft    how far he had to go to his ideal spot (ft)
  hip_speed_release_fps  hip speed when the shot is taken (ft/s)
  angle_offset_short_ft  where he stopped against the puck line (ft, + short side)
  depth_error_ft         depth against his usual (ft, + further out)

Spearman correlations of each difference with the difference in net given
away, p-values from 10,000 shuffles, Holm-adjusted across the measures. Also
checked: whether similar passes really are alike (do the K similar reps' set
rate rank his reps better than K random reps from the same side?), and the
same tests for K = 3 and 7.

Outputs:
  data/derived/own_best.csv              one row per rep: matches and both reps' numbers
  reports/methods/own_best_tests.csv     the tests above, for K = 3, 5 and 7
  app/data/own_best.json                 per-rep comparison and summary for the web app

Run: PYTHONPATH=src python -m creasegis.own_best   (after eyes_and_slide and in_time)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from statsmodels.stats.multitest import multipletests

from .load import REPO_ROOT

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
APP_DATA = REPO_ROOT / "app" / "data"

K = 5
K_CHECK = (3, 5, 7)
N_PERM = 10000
N_RANDOM = 2000
RNG = np.random.default_rng(2028)

FEATURES = ["release_x", "release_y", "pass_lateral_ft", "puck_clock_s"]
MEASURES = {
    "head_on_shooter_s": "Head on the shooter",
    "push_start_s": "Start of his push",
    "peak_hip_speed_fps": "Hardest push",
    "distance_to_spot_ft": "Distance to his spot",
    "hip_speed_release_fps": "Hip speed at the shot",
    "angle_offset_short_ft": "Where he stopped against the puck line",
    "depth_error_ft": "Depth against his usual",
}


def roc_auc_score(y, score) -> float:
    """Chance a rep he made scores higher than one he missed (ties count half)."""
    y = np.asarray(y, bool)
    score = np.asarray(score, float)
    a, b = score[y][:, None], score[~y][None, :]
    return float(((a > b) + 0.5 * (a == b)).mean())


def load_inputs() -> pd.DataFrame:
    r = pd.read_csv(DERIVED / "shot_report.csv")
    tb = pd.read_csv(DERIVED / "time_budget.csv")[["shot_id", "read_s", "distance_to_spot_ft"]]
    it = pd.read_csv(DERIVED / "in_time.csv")[["shot_id", "puck_clock_s"]]
    ey = pd.read_csv(DERIVED / "eyes_and_slide.csv")[["shot_id", "head_on_shooter_s", "push_start_s"]]
    d = r.merge(tb, on="shot_id").merge(it, on="shot_id").merge(ey, on="shot_id")
    d["set"] = d.set_at_release.astype(str).str.lower().eq("true")
    return d.sort_values("shot_seq").reset_index(drop=True)


def neighbours(d: pd.DataFrame, k: int) -> dict[int, list[int]]:
    """Row index -> the k most similar reps on the same side, nearest first."""
    out = {}
    for _, g in d.groupby("shooter_side"):
        z = ((g[FEATURES] - g[FEATURES].mean()) / g[FEATURES].std()).to_numpy()
        idx = g.index.to_numpy()
        for a in range(len(g)):
            dist = np.sqrt(((z - z[a]) ** 2).sum(axis=1))
            dist[a] = np.inf
            order = np.argsort(dist, kind="stable")[:k]
            out[int(idx[a])] = [int(idx[o]) for o in order]
    return out


def pick_best(d: pd.DataFrame, nb: list[int]) -> tuple[int, bool]:
    g = d.loc[nb]
    made = g[g.set]
    pool = made if len(made) else g
    best = pool.sort_values(["gap_in2", "btp_margin_s"], ascending=[True, False]).index[0]
    return int(best), bool(len(made))


def per_rep(d: pd.DataFrame, nbs: dict[int, list[int]]) -> pd.DataFrame:
    rows = []
    for i, nb in nbs.items():
        s = d.loc[i]
        b, any_set = pick_best(d, nb)
        t = d.loc[b]
        g = d.loc[nb]
        row = {
            "shot_id": s.shot_id, "shot_seq": int(s.shot_seq), "shooter_side": s.shooter_side,
            "goalie_side": s.goalie_side, "set": bool(s.set), "not_set_reason": s.not_set_reason,
            "similar": " ".join(d.shot_id[j] for j in nb),
            "similar_set": int(g.set.sum()),
            "best_id": t.shot_id, "best_seq": int(t.shot_seq), "best_set": bool(t.set), "any_similar_set": any_set,
            "match_release_ft": float(np.hypot(s.release_x - t.release_x, s.release_y - t.release_y)),
            "match_width_ft": float(s.pass_lateral_ft - t.pass_lateral_ft),
            "match_clock_s": float(s.puck_clock_s - t.puck_clock_s),
        }
        row["set_from_pass_s"] = s.set_t_s - s.pass_t_s
        row["best_set_from_pass_s"] = t.set_t_s - t.pass_t_s
        for m in [*MEASURES, "gap_in2", "btp_margin_s"]:
            row[m] = s[m]
            row[f"best_{m}"] = t[m]
            row[f"usual_{m}"] = g[m].median()
        rows.append(row)
    return pd.DataFrame(rows).sort_values("shot_seq").reset_index(drop=True)


def perm_spearman(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    ok = ~(np.isnan(x) | np.isnan(y))
    x, y = x[ok], y[ok]
    rho = spearmanr(x, y).statistic
    rx, ry = pd.Series(x).rank().to_numpy(), pd.Series(y).rank().to_numpy()
    hits = 0
    for _ in range(N_PERM):
        hits += abs(np.corrcoef(rx, RNG.permutation(ry))[0, 1]) >= abs(rho) - 1e-12
    return float(rho), (hits + 1) / (N_PERM + 1)


def tests(d: pd.DataFrame, k: int) -> pd.DataFrame:
    nbs = neighbours(d, k)
    rows = []
    # differences from his usual (median of the k similar reps)
    diff = pd.DataFrame({m: [d.at[i, m] - d.loc[nb, m].median() for i, nb in nbs.items()]
                         for m in [*MEASURES, "gap_in2"]}, index=list(nbs))
    for m, label in MEASURES.items():
        rho, p = perm_spearman(diff[m].to_numpy(float), diff.gap_in2.to_numpy(float))
        rows.append({"k": k, "test": "difference vs net given away", "measure": m, "label": label,
                     "n": int(diff[m].notna().sum()), "value": rho, "p": p})
    out = pd.DataFrame(rows)
    out["holm_p"] = multipletests(out.p, method="holm")[1]

    # still-sliding reps against their usual on the same look
    extra = []
    for reason in ("still moving", "off angle", "set"):
        sel = d.not_set_reason.loc[diff.index].eq(reason).to_numpy()
        for m in ("push_start_s", "peak_hip_speed_fps", "hip_speed_release_fps", "angle_offset_short_ft"):
            v = diff[m].to_numpy(float)[sel]
            v = v[~np.isnan(v)]
            # sign-flip test of the median difference against zero
            obs = np.median(v)
            null = np.array([np.median(v * RNG.choice([-1, 1], len(v))) for _ in range(N_PERM)])
            p = (np.sum(np.abs(null) >= abs(obs) - 1e-12) + 1) / (N_PERM + 1)
            extra.append({"k": k, "test": f"median difference from his usual, {reason} reps", "measure": m,
                          "label": MEASURES[m], "n": int(len(v)), "value": float(obs), "p": float(p), "holm_p": np.nan})

    # are similar passes alike? similar reps' set rate as a score for his own set, vs random reps
    rate = np.array([d.loc[nb, "set"].mean() for nb in nbs.values()])
    y = d.set.loc[list(nbs)].to_numpy()
    auc = roc_auc_score(y, rate)
    rand = []
    for _ in range(N_RANDOM):
        rr = []
        for i in nbs:
            pool = d.index[(d.shooter_side == d.at[i, "shooter_side"]) & (d.index != i)].to_numpy()
            rr.append(d.loc[RNG.choice(pool, k, replace=False), "set"].mean())
        rand.append(roc_auc_score(y, rr))
    rand = np.array(rand)
    extra.append({"k": k, "test": "similar reps' set rate ranks his reps (AUC)", "measure": "set", "label": "Set in time",
                  "n": int(len(y)), "value": float(auc), "p": float((np.sum(rand >= auc) + 1) / (N_RANDOM + 1)),
                  "holm_p": np.nan, "random_auc_median": float(np.median(rand))})
    return pd.concat([out, pd.DataFrame(extra)], ignore_index=True)


def summary(d: pd.DataFrame, reps: pd.DataFrame, t: pd.DataFrame) -> dict:
    late = reps[~reps.set]
    tk = t[t.k == K]
    corr = tk[tk.test == "difference vs net given away"].set_index("measure")
    side = tk[tk.test.str.startswith("median difference")]
    auc = tk[tk.test.str.contains("AUC")].iloc[0]
    still = side[side.test.str.endswith("still moving reps")].set_index("measure")

    def r3(v):
        return round(float(v), 3)

    return {
        "k": K,
        "n": int(len(reps)),
        "n_late": int(len(late)),
        "late_best_set": int(late.best_set.sum()),
        "late_extra_vs_usual_in2": round(float((late.gap_in2 - late.usual_gap_in2).median())),
        "late_extra_vs_best_in2": round(float((late.gap_in2 - late.best_gap_in2).median())),
        "set_extra_vs_usual_in2": round(float((reps[reps.set].gap_in2 - reps[reps.set].usual_gap_in2).median())),
        "match": {
            "release_ft": round(float(reps.match_release_ft.median()), 1),
            "width_ft": round(float(reps.match_width_ft.abs().median()), 1),
            "clock_s": round(float(reps.match_clock_s.abs().median()), 2),
        },
        "corr": {m: [r3(corr.at[m, "value"]), r3(corr.at[m, "holm_p"])] for m in corr.index},
        "still": {m: [r3(still.at[m, "value"]), r3(still.at[m, "p"]), int(still.at[m, "n"])] for m in still.index},
        "auc": r3(auc.value), "auc_random": r3(auc.random_auc_median), "auc_p": r3(auc.p),
        "k_check": {int(k): {m: r3(g.set_index("measure").at[m, "value"]) for m in ("push_start_s", "peak_hip_speed_fps", "angle_offset_short_ft")}
                    for k, g in t[t.test == "difference vs net given away"].groupby("k")},
    }


def app_rows(reps: pd.DataFrame) -> list[list]:
    """Compact per-rep rows for the web app. Order is documented in own_best.md."""
    def f(v, dp):
        return None if pd.isna(v) else round(float(v), dp)

    out = []
    for r in reps.itertuples():
        row = [r.shot_id, r.best_id, int(r.best_set), int(r.any_similar_set), r.similar.split(), int(r.similar_set),
               f(r.match_release_ft, 1), f(r.match_width_ft, 1), f(r.match_clock_s, 2),
               f(r.set_from_pass_s, 2), f(r.best_set_from_pass_s, 2)]
        for m, dp in (("head_on_shooter_s", 2), ("push_start_s", 2), ("peak_hip_speed_fps", 1),
                      ("hip_speed_release_fps", 1), ("angle_offset_short_ft", 2), ("gap_in2", 0), ("btp_margin_s", 2)):
            row.append([f(getattr(r, m), dp), f(getattr(r, f"best_{m}"), dp), f(getattr(r, f"usual_{m}"), dp)])
        out.append(row)
    return out


def main() -> None:
    d = load_inputs()
    reps = per_rep(d, neighbours(d, K))
    t = pd.concat([tests(d, k) for k in K_CHECK], ignore_index=True)
    DERIVED.mkdir(parents=True, exist_ok=True)
    reps.round(4).to_csv(DERIVED / "own_best.csv", index=False)
    t.round(4).to_csv(METHODS / "own_best_tests.csv", index=False)
    payload = {"summary": summary(d, reps, t), "shots": app_rows(reps)}
    (APP_DATA / "own_best.json").write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False))
    s = payload["summary"]
    print(f"{s['n']} reps, K={K}. Late reps: {s['n_late']}, best similar rep set in time on {s['late_best_set']}.")
    print(f"Matches: release {s['match']['release_ft']} ft apart, width {s['match']['width_ft']} ft, clock {s['match']['clock_s']} s (medians)")
    print(f"Late reps gave away {s['late_extra_vs_usual_in2']} in² more than his usual on the same look ({s['late_extra_vs_best_in2']} more than his best)")
    print(t[t.k == K][["test", "measure", "n", "value", "p", "holm_p"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
