"""How many shots does it take to rate a goalie? How the numbers settle as reps are added.

Every number in this entry comes from one practice of 73 clean shots. This
step asks how far each one could still move, how that shrinks as shots are
added, and how many shots a team would need before the same numbers can be
trusted for any goalie.

Four measures, the ones the findings rest on:

  set         share of shots he is set in time (Beat the Pass margin above zero)
  gap         net given away per shot against his ideal spot (in²)
  late_cost   extra net given away when he isn't set, against when he is (in²)
  wide_pass   the expected ready model's pass-width effect (odds per foot)

How sure each one is after n shots comes from drawing n shots with
replacement from his 73, 2,000 times for each n, and taking the middle 90% of
the estimates. Past 73 shots that is a projection: it assumes his next shots
look like these ones (same drill, same mix of passes). The shots are treated
as independent reps.

For the model, the question is whether a fit on n shots finds the wide-pass
effect at all: its 90% interval sits wholly below "no effect". Shots are
simulated from the fitted model rather than resampled, with pass widths drawn
from this practice, for a goalie who loses wide passes as much as P0001 and
for one who loses them half as much. Fitting this model on resampled shots
would quietly assume the effect is exactly what this practice showed.

Three more checks:
  learning curve   the model fitted on n of the 73 shots, scored on the rest
                   (Brier skill against his base rate), to see whether it was
                   still getting better when the shots ran out
  practice order   the set rate and the model refitted after each shot in the
                   order they were taken, the "improving over time" view
  shots needed     shots for each measure to reach a stated precision, for him
                   and for any goalie, and to tell two goalies apart

Outputs:
  reports/methods/shots_needed_curves.csv    per measure and shot count: estimate and 90% range
  reports/methods/shots_needed.csv           shots needed for each target
  reports/methods/shots_needed_order.csv     estimates after each shot, in practice order
  reports/methods/shots_needed_learning.csv  held-out skill against training shots
  reports/figures/shots_needed.png
  app/data/shots_needed.json                 everything the web app's section draws

Run: PYTHONPATH=src python -m creasegis.shots_needed   (after expected_ready)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.special import expit
from scipy.stats import norm

from .expected_ready import Model, build_inputs
from .load import REPO_ROOT

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
FIGURES = REPO_ROOT / "reports" / "figures"
APP_DATA = REPO_ROOT / "app" / "data"

PRACTICE = 73                       # clean shots in this practice
N_GRID = np.unique(np.r_[np.arange(10, 401, 5), PRACTICE])
N_GRID_MODEL = np.unique(np.r_[np.arange(10, 101, 5), np.arange(110, 401, 10), PRACTICE])
N_BOOT = 2000
N_SIM = 300                         # model fits per shot count and effect size
N_LEARN = 300
BLOCKER_FACE = 120                  # in², 8 x 15 in
Z90 = norm.ppf(0.95)
RNG = np.random.default_rng(2027)

TARGETS = {
    "set_pm10": "Set rate to within 10 points either way (90%)",
    "set_pm5": "Set rate to within 5 points either way (90%)",
    "gap_pm30": "Net given away per shot to within a quarter blocker face, 30 in² (90%)",
    "late_cost_pm30": "Cost of being late to within 30 in² (90%)",
    "late_cost_found": "Cost of being late clear of zero, 9 times in 10",
    "wide_found_same": "Model finds the wide-pass effect 9 times in 10, goalie as affected as P0001",
    "wide_found_half": "Model finds the wide-pass effect 9 times in 10, goalie half as affected",
    "tell_set_15": "Tell two goalies 15 points apart in set rate (per goalie, 80% power)",
    "tell_gap_60": "Tell two goalies half a blocker face (60 in²) apart in net per shot (per goalie, 80% power)",
}


def load() -> pd.DataFrame:
    r = pd.read_csv(DERIVED / "shot_report.csv")
    x = build_inputs(r).merge(r[["shot_id", "shot_seq", "gap_in2"]], on="shot_id")
    return x.sort_values("shot_seq").reset_index(drop=True)


# ---------------------------------------------------------------- resampled measures
def boot_curves(x: pd.DataFrame) -> pd.DataFrame:
    """Middle 90% of each measure when n of his shots are drawn with replacement."""
    y = x.set.to_numpy()
    g = x.gap_in2.to_numpy()
    observed = {"set": 100 * y.mean(), "gap": g.mean(), "late_cost": g[y == 0].mean() - g[y == 1].mean()}
    rows = []
    for n in N_GRID:
        idx = RNG.integers(0, len(x), (N_BOOT, n))
        ys, gs = y[idx], g[idx]
        n_late = (1 - ys).sum(1)
        ok = (n_late >= 2) & (n_late <= n - 2)
        late = (gs * (1 - ys)).sum(1)[ok] / n_late[ok]
        sett = (gs * ys).sum(1)[ok] / (n - n_late[ok])
        for measure, est, scale in [("set", ys.mean(1), 100), ("gap", gs.mean(1), 1), ("late_cost", late - sett, 1)]:
            lo, mid, hi = np.percentile(scale * est, [5, 50, 95])
            row = {"measure": measure, "n": int(n), "observed": observed[measure], "lo90": lo, "median": mid, "hi90": hi,
                   "half_width": (hi - lo) / 2, "draws": len(est)}
            if measure == "late_cost":
                row["share_clear_of_zero"] = float(np.mean(lo_clear(late, sett, n_late[ok], gs[ok], ys[ok])))
            rows.append(row)
    return pd.DataFrame(rows)


def lo_clear(late, sett, n_late, gs, ys) -> np.ndarray:
    """Whether a Welch 90% interval for late minus set, on each drawn sample, sits above zero."""
    n = gs.shape[1]
    var_late = ((gs - late[:, None]) ** 2 * (1 - ys)).sum(1) / np.maximum(n_late - 1, 1)
    var_set = ((gs - sett[:, None]) ** 2 * ys).sum(1) / np.maximum(n - n_late - 1, 1)
    se = np.sqrt(var_late / n_late + var_set / (n - n_late))
    return (late - sett) - Z90 * se > 0


# ---------------------------------------------------------------- the model
def model_power(x: pd.DataFrame, m_all: Model) -> pd.DataFrame:
    """Chance a fit on n simulated shots puts the pass-width effect's 90% interval below zero."""
    w = x.pass_lateral_ft.to_numpy()
    b0 = m_all.beta[0] - m_all.beta[1] * m_all.mu[0] / m_all.sd[0]     # intercept on the raw scale
    b1 = m_all.beta[1] / m_all.sd[0]                                     # log odds per foot
    rows = []
    for label, slope in [("same", b1), ("half", b1 / 2)]:
        # keep the average set rate where it is when the effect is halved
        intercept = b0 + (b1 - slope) * w.mean()
        for n in N_GRID_MODEL:
            found, width = 0, []
            for _ in range(N_SIM):
                ws = w[RNG.integers(0, len(w), n)]
                ys = (RNG.random(n) < expit(intercept + slope * ws)).astype(float)
                if ys.min() == ys.max():
                    continue          # all set or all late: the fit can't see anything
                m = Model(ws[:, None], ys)
                s = np.sqrt(m.cov[1, 1])
                found += m.beta[1] + Z90 * s < 0
                width.append(np.exp(2 * Z90 * s / m.sd[0]))
            rows.append({"measure": f"wide_pass_{label}", "n": int(n), "odds_per_ft_true": float(np.exp(slope)),
                         "share_found_raw": found / N_SIM, "median_interval_ratio": float(np.median(width))})
    out = pd.DataFrame(rows)
    # more shots can't make the effect harder to find, so smooth out simulation noise with a monotone fit
    out["share_found"] = out.groupby("measure").share_found_raw.transform(lambda v: monotone(v.to_numpy()))
    return out


def monotone(v: np.ndarray) -> np.ndarray:
    """Least-squares non-decreasing fit (pool adjacent violators)."""
    blocks = [[float(a), 1] for a in v]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] > blocks[i + 1][0]:
            (a, n), (b, m) = blocks[i], blocks[i + 1]
            blocks[i:i + 2] = [[(a * n + b * m) / (n + m), n + m]]
            i = max(i - 1, 0)
        else:
            i += 1
    return np.concatenate([np.full(n, a) for a, n in blocks])


def learning_curve(x: pd.DataFrame) -> pd.DataFrame:
    """Fit on n of the 73 shots, score on the rest: Brier skill against the training base rate."""
    X = x[["pass_lateral_ft"]].to_numpy(float)
    y = x.set.to_numpy()
    rows = []
    for n in range(15, 64, 4):
        skill = []
        for _ in range(N_LEARN):
            tr = RNG.permutation(len(y))
            tr, te = tr[:n], tr[n:]
            if y[tr].min() == y[tr].max():
                continue
            p = Model(X[tr], y[tr]).predict(X[te])
            base = np.mean((y[tr].mean() - y[te]) ** 2)
            skill.append(1 - np.mean((p - y[te]) ** 2) / base)
        lo, mid, hi = np.percentile(skill, [25, 50, 75])
        rows.append({"n_train": n, "n_test": len(y) - n, "brier_skill_median": mid, "brier_skill_q25": lo,
                     "brier_skill_q75": hi, "share_beats_base_rate": float(np.mean(np.array(skill) > 0))})
    return pd.DataFrame(rows)


def practice_order(x: pd.DataFrame) -> pd.DataFrame:
    """Estimates after each shot, in the order they were taken (glove block, then blocker block)."""
    X = x[["pass_lateral_ft"]].to_numpy(float)
    y = x.set.to_numpy()
    rows = []
    for k in range(10, len(x) + 1):
        p = y[:k].mean()
        se = np.sqrt(p * (1 - p) / k)
        row = {"shots": k, "shot_seq": int(x.shot_seq.iloc[k - 1]), "set_pct": 100 * p,
               "set_lo90": 100 * max(0, p - Z90 * se), "set_hi90": 100 * min(1, p + Z90 * se),
               "gap_in2": x.gap_in2.iloc[:k].mean()}
        if 0 < y[:k].sum() < k:
            m = Model(X[:k], y[:k])
            b, s = m.beta[1], np.sqrt(m.cov[1, 1])
            row.update({"odds_per_ft": np.exp(b / m.sd[0]), "odds_lo90": np.exp((b - Z90 * s) / m.sd[0]),
                        "odds_hi90": np.exp((b + Z90 * s) / m.sd[0])})
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- shots needed
def first_n(df: pd.DataFrame, col: str, ok) -> int | None:
    """Smallest shot count from which the condition holds for every larger count in the grid."""
    good = ok(df[col].to_numpy())
    for i in range(len(good)):
        if good[i:].all():
            return int(df.n.iloc[i])
    return None


def shots_needed(curves: pd.DataFrame, power: pd.DataFrame, x: pd.DataFrame) -> pd.DataFrame:
    c = {m: g.reset_index(drop=True) for m, g in curves.groupby("measure")}
    p = {m: g.reset_index(drop=True) for m, g in power.groupby("measure")}
    sd_gap = x.gap_in2.std()
    z_power = norm.ppf(0.975) + norm.ppf(0.80)

    def binom(pct, d):        # shots for a 90% interval of +/- d points
        return int(np.ceil(Z90**2 * pct * (100 - pct) / d**2))

    rows = [
        ("set_pm10", first_n(c["set"], "half_width", lambda v: v <= 10), binom(50, 10)),
        ("set_pm5", first_n(c["set"], "half_width", lambda v: v <= 5), binom(50, 5)),
        ("gap_pm30", first_n(c["gap"], "half_width", lambda v: v <= 30), None),
        ("late_cost_pm30", first_n(c["late_cost"], "half_width", lambda v: v <= 30), None),
        ("late_cost_found", first_n(c["late_cost"], "share_clear_of_zero", lambda v: v >= 0.9), None),
        ("wide_found_same", first_n(p["wide_pass_same"], "share_found", lambda v: v >= 0.9), None),
        ("wide_found_half", first_n(p["wide_pass_half"], "share_found", lambda v: v >= 0.9), None),
        # two goalies either side of 65% and 80%, and a gap SD like his
        ("tell_set_15", None, int(np.ceil(z_power**2 * (0.65 * 0.35 + 0.80 * 0.20) / 0.15**2))),
        ("tell_gap_60", None, int(np.ceil(2 * z_power**2 * sd_gap**2 / 60**2))),
    ]
    out = pd.DataFrame(rows, columns=["target", "shots_this_goalie", "shots_any_goalie"])
    out["what"] = out.target.map(TARGETS)
    now = {"set_pm10": c["set"], "set_pm5": c["set"], "gap_pm30": c["gap"], "late_cost_pm30": c["late_cost"]}
    out["half_width_at_73"] = out.target.map(
        lambda t: float(now[t].loc[now[t].n == PRACTICE, "half_width"].iloc[0]) if t in now else np.nan)
    shown = {"late_cost_found": (c["late_cost"], "share_clear_of_zero"),
             "wide_found_same": (p["wide_pass_same"], "share_found"),
             "wide_found_half": (p["wide_pass_half"], "share_found")}
    out["share_at_73"] = out.target.map(
        lambda t: float(shown[t][0].loc[shown[t][0].n == PRACTICE, shown[t][1]].iloc[0]) if t in shown else np.nan)
    best = out[["shots_this_goalie", "shots_any_goalie"]].max(axis=1)
    out["practices"] = np.round(best / PRACTICE, 1)
    return out


# ---------------------------------------------------------------- outputs
def figure(curves: pd.DataFrame, power: pd.DataFrame, order: pd.DataFrame, path=None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path = path or FIGURES / "shots_needed.png"
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.4))
    ink, band = "#2a6fb0", "#2a6fb0"

    def funnel(ax, m, title, unit):
        d = curves[curves.measure == m]
        ax.fill_between(d.n, d.lo90, d.hi90, color=band, alpha=0.18, lw=0, label="90% range")
        ax.plot(d.n, d.observed, color=ink, lw=2)
        ax.set_title(title, fontsize=10.5, loc="left")
        ax.set_ylabel(unit)

    funnel(axes[0, 0], "set", "Set in time: how far it could still move", "% of shots")
    funnel(axes[0, 1], "gap", "Net given away per shot", "in²")
    funnel(axes[1, 0], "late_cost", "Extra net given away when he isn't set", "in²")
    ax = axes[1, 1]
    for m, label, ls in [("wide_pass_same", "As affected as P0001", "-"), ("wide_pass_half", "Half as affected", "--")]:
        d = power[power.measure == m]
        ax.plot(d.n, 100 * d.share_found, color=ink, lw=2, ls=ls, label=label)
    ax.axhline(90, color="#888", lw=0.8, ls=":")
    ax.set_ylim(0, 102)
    ax.set_title("Chance the model finds the wide-pass effect", fontsize=10.5, loc="left")
    ax.set_ylabel("% of fits")
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    for a in axes.flat:
        a.axvline(PRACTICE, color="#d64532", lw=1, ls="--")
        a.text(PRACTICE + 4, a.get_ylim()[0] + 0.04 * np.ptp(a.get_ylim()), "this practice (73 shots)", color="#d64532", fontsize=8)
        a.set_xlim(0, 400)
        a.set_xlabel("Shots")
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
    fig.suptitle("How many shots does it take? Past 73 shots, projected from this practice", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def app_json(curves, power, needed, order, learn, path=None) -> None:
    path = path or APP_DATA / "shots_needed.json"
    r1 = lambda v: None if pd.isna(v) else round(float(v), 1)
    need = needed.set_index("target")
    payload = {
        "practice": PRACTICE,
        # [shots, 5th, 95th percentile] per measure; observed is the value from all 73 shots
        "funnel": {m: [[int(r.n), r1(r.lo90), r1(r.hi90)] for _, r in g.iterrows()]
                   for m, g in curves.groupby("measure")},
        "observed": {m: round(float(g.observed.iloc[0]), 2) for m, g in curves.groupby("measure")},
        # [shots, % of fits that find the effect] for each effect size
        "found": {m.replace("wide_pass_", ""): [[int(r.n), round(100 * r.share_found)] for _, r in g.iterrows()]
                  for m, g in power.groupby("measure")},
        "odds_per_ft": {m.replace("wide_pass_", ""): round(float(g.odds_per_ft_true.iloc[0]), 3)
                        for m, g in power.groupby("measure")},
        "needed": {t: {"him": None if pd.isna(r.shots_this_goalie) else int(r.shots_this_goalie),
                       "any": None if pd.isna(r.shots_any_goalie) else int(r.shots_any_goalie),
                       "now": r1(r.half_width_at_73),
                       "share_now": None if pd.isna(r.share_at_73) else round(100 * r.share_at_73)}
                   for t, r in need.iterrows()},
        "order": [[int(r.shots), r1(r.set_pct), r1(r.set_lo90), r1(r.set_hi90),
                   None if pd.isna(r.get("odds_per_ft")) else round(r.odds_per_ft, 3),
                   None if pd.isna(r.get("odds_lo90")) else round(r.odds_lo90, 3),
                   None if pd.isna(r.get("odds_hi90")) else round(r.odds_hi90, 3)] for _, r in order.iterrows()],
        "learning": [[int(r.n_train), round(r.brier_skill_median, 3), round(r.share_beats_base_rate, 2)]
                     for r in learn.itertuples()],
        "blocker_face": BLOCKER_FACE,
    }
    path.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False))


def main() -> None:
    x = load()
    m_all = Model(x[["pass_lateral_ft"]].to_numpy(float), x.set.to_numpy())
    curves = boot_curves(x)
    power = model_power(x, m_all)
    learn = learning_curve(x)
    order = practice_order(x)
    needed = shots_needed(curves, power, x)

    METHODS.mkdir(parents=True, exist_ok=True)
    pd.concat([curves, power]).round(4).to_csv(METHODS / "shots_needed_curves.csv", index=False)
    needed.round(3).to_csv(METHODS / "shots_needed.csv", index=False)
    order.round(4).to_csv(METHODS / "shots_needed_order.csv", index=False)
    learn.round(4).to_csv(METHODS / "shots_needed_learning.csv", index=False)
    figure(curves, power, order)
    app_json(curves, power, needed, order, learn)

    pd.set_option("display.width", 250)
    print(needed.drop(columns="what").to_string(index=False))
    at = curves[curves.n.isin([20, 40, PRACTICE, 146, 292])]
    print(at.round(1).to_string(index=False))
    print(power[power.n.isin([20, 40, PRACTICE, 150, 300])].round(2).to_string(index=False))
    print(learn.round(3).to_string(index=False))
    print(order[order.shots.isin([15, 20, 25, 30, 41, 50, 60, 73])].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
