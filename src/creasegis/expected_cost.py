"""Expected cost per pass: how much net a pass should cost him, against what it did.

The expected ready model (expected_ready.py) gives the chance he is set before
the release on a pass that wide. Being set or not changes how much net he gives
away (gap_in2, net open compared with his ideal-self ghost). Putting the two
together gives, for every pass, the net we'd expect him to give away:

    expected gap = p * (mean gap when set) + (1 - p) * (mean gap when not set)

where p is his expected chance of being set on that pass. The part that comes
from not being set,

    late cost = (1 - p) * (mean gap when not set - mean gap when set),

is what the pass costs him through late or off-line setups. It grows with pass
width because p falls. This is the shot difficulty the pass creates before the
shooter does anything: the same shot is harder to stop when the pass across
made him move.

Every shot's expected values come from fits on the other 72 shots
(leave-one-out), so no shot helps predict itself. Intervals are from 2,000
bootstrap resamples of shots, refitting both parts each time.

Mean gap inside each state is a plain average. A pass-width slope inside each
state was tested and left out: neither slope is distinguishable from zero and
the held-out error gets worse with them (reports/methods/expected_cost_fit.csv).

Outputs:
  data/derived/expected_cost.csv          per shot: expected gap, late cost, actual gap, difference
  reports/methods/expected_cost.csv       headline estimates with 90% intervals
  reports/methods/expected_cost_fit.csv   held-out error against simpler baselines
  reports/methods/expected_cost_calibration.csv   expected vs actual by pass-width third
  reports/figures/expected_cost.png       expected net given away against pass width
  app/data/expected_cost.json             curve, shots and headline numbers for the web app

Run: PYTHONPATH=src python -m creasegis.expected_cost
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.stats import trim_mean

from .expected_ready import FEATURES, Model, build_inputs
from .load import REPO_ROOT

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
FIGURES = REPO_ROOT / "reports" / "figures"
APP_DATA = REPO_ROOT / "app" / "data"

NET_IN2 = 72 * 48        # 6 by 4 ft net mouth
N_BOOT = 2000
AT_FT = (5, 20)          # pass widths quoted in the write-up, same as expected_ready.md


def load_inputs() -> pd.DataFrame:
    r = pd.read_csv(DERIVED / "shot_report.csv")
    x = build_inputs(r)
    return x.merge(r[["shot_id", "gap_in2", "not_set_reason"]], on="shot_id", how="left").dropna(subset=["gap_in2"])


class CostModel:
    """Expected ready chance times the mean gap in each state."""

    def __init__(self, w: np.ndarray, y: np.ndarray, gap: np.ndarray):
        self.ready = Model(w[:, None], y)
        self.mu_set = float(gap[y == 1].mean())
        self.mu_late = float(gap[y == 0].mean())

    def predict(self, w: np.ndarray) -> dict[str, np.ndarray]:
        p = self.ready.predict(np.asarray(w, float)[:, None])
        diff = self.mu_late - self.mu_set
        return {"p": p, "expected": self.mu_set + (1 - p) * diff, "late_cost": (1 - p) * diff}


def slope_fit(w, y, gap):
    """Tested alternative: a pass-width slope for the gap inside each state."""
    ready = Model(w[:, None], y)
    lines = {s: np.polyfit(w[y == s], gap[y == s], 1) for s in (0, 1)}

    def predict(wn):
        p = ready.predict(np.asarray(wn, float)[:, None])
        return p * np.polyval(lines[1], wn) + (1 - p) * np.polyval(lines[0], wn)
    return predict, lines


def leave_one_out(w, y, gap):
    n = len(y)
    out = {k: np.empty(n) for k in ("p", "expected", "late_cost", "mean_only", "linear", "slopes")}
    for i in range(n):
        k = np.arange(n) != i
        pred = CostModel(w[k], y[k], gap[k]).predict(w[i:i + 1])
        for key in ("p", "expected", "late_cost"):
            out[key][i] = pred[key][0]
        out["mean_only"][i] = gap[k].mean()
        out["linear"][i] = np.polyval(np.polyfit(w[k], gap[k], 1), w[i])
        out["slopes"][i] = slope_fit(w[k], y[k], gap[k])[0](w[i:i + 1])[0]
    return out


def bootstrap(w, y, gap, grid, n_boot=N_BOOT, seed=11):
    """Refit on resampled shots; returns the expected curve on the grid and the headline numbers per draw."""
    rng = np.random.default_rng(seed)
    curves, stats = [], []
    at = np.array(AT_FT, float)
    while len(stats) < n_boot:
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        m = CostModel(w[i], y[i], gap[i])
        g = m.predict(grid)
        a = m.predict(at)
        curves.append(g["expected"])
        stats.append([m.mu_set, m.mu_late, m.mu_late - m.mu_set, *a["expected"], *a["late_cost"],
                      m.predict(w)["late_cost"].mean(), trimmed_cost(y[i], gap[i])])
    return np.array(curves), np.array(stats)


STAT_NAMES = ["gap_when_set_in2", "gap_when_not_set_in2", "cost_of_not_being_set_in2",
              *[f"expected_gap_at_{ft}ft_in2" for ft in AT_FT],
              *[f"late_cost_at_{ft}ft_in2" for ft in AT_FT],
              "mean_late_cost_per_pass_in2", "cost_of_not_being_set_trimmed_in2"]


def trimmed_cost(y, gap, cut=0.1):
    """Robustness: the cost of not being set with the top and bottom 10% of gaps in each state trimmed."""
    return float(trim_mean(gap[y == 0], cut) - trim_mean(gap[y == 1], cut))


def estimates(m: CostModel, w: np.ndarray, y: np.ndarray, gap: np.ndarray, stats: np.ndarray) -> pd.DataFrame:
    at = np.array(AT_FT, float)
    a = m.predict(at)
    point = [m.mu_set, m.mu_late, m.mu_late - m.mu_set, *a["expected"], *a["late_cost"],
             m.predict(w)["late_cost"].mean(), trimmed_cost(y, gap)]
    lo, hi = np.percentile(stats, [5, 95], axis=0)
    return pd.DataFrame({"estimate": STAT_NAMES, "value_in2": point, "lo90": lo, "hi90": hi,
                         "value_pct_of_net": 100 * np.array(point) / NET_IN2})


def fit_table(gap, loo, y) -> pd.DataFrame:
    mse_base = np.mean((gap - loo["mean_only"]) ** 2)

    def row(name, pred):
        err = gap - pred
        return {"model": name, "rmse_in2": float(np.sqrt(np.mean(err ** 2))), "mae_in2": float(np.mean(np.abs(err))),
                "variance_explained_vs_mean": float(1 - np.mean(err ** 2) / mse_base)}
    rows = [row("expected ready x mean gap by state (used)", loo["expected"]),
            row("same, with a pass-width slope in each state (tested)", loo["slopes"]),
            row("gap straight on pass width (baseline)", loo["linear"]),
            row("mean gap, no inputs (baseline)", loo["mean_only"])]
    # what the model would score if it knew whether he was set (upper bound for this structure)
    k_set = np.array([gap[(y == y[i]) & (np.arange(len(y)) != i)].mean() for i in range(len(y))])
    rows.append(row("mean gap by state, state known after the fact (ceiling)", k_set))
    return pd.DataFrame(rows)


def calibration(w, loo, gap) -> pd.DataFrame:
    """Expected against actual average gap for the shortest, middle and widest third of passes."""
    bins = pd.qcut(w, 3, labels=["shortest third", "middle third", "widest third"])
    d = pd.DataFrame({"width": w, "expected": loo["expected"], "actual": gap})
    return d.groupby(bins, observed=True).agg(n=("actual", "size"), mean_width_ft=("width", "mean"),
                                               expected_in2=("expected", "mean"),
                                               actual_in2=("actual", "mean")).reset_index(names="passes")


def figure(x, m, grid, curves, path=None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path = path or FIGURES / "expected_cost.png"
    pred = m.predict(grid)
    band = np.percentile(curves, [5, 95], axis=0)

    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.fill_between(grid, 0, m.mu_set, color="#9aa7b4", alpha=0.45, lw=0,
                    label=f"Given away even when set ({m.mu_set:.0f} in²)")
    ax.fill_between(grid, m.mu_set, pred["expected"], color="#d64532", alpha=0.35, lw=0,
                    label="Added by not being set in time")
    ax.fill_between(grid, band[0], band[1], color="#1b2a3a", alpha=0.10, lw=0, label="90% interval")
    ax.plot(grid, pred["expected"], color="#1b2a3a", lw=2.2, label="Expected net given away")

    # actual average by pass-width third, with a bootstrap 90% interval
    w, gap = x.pass_lateral_ft.to_numpy(), x.gap_in2.to_numpy()
    rng = np.random.default_rng(3)
    thirds = pd.qcut(w, 3, labels=False)
    for idx in (np.flatnonzero(thirds == k) for k in range(3)):
        boots = [gap[rng.choice(idx, len(idx))].mean() for _ in range(2000)]
        lo, hi = np.percentile(boots, [5, 95])
        ax.errorbar(w[idx].mean(), gap[idx].mean(), yerr=[[gap[idx].mean() - lo], [hi - gap[idx].mean()]],
                    fmt="o", color="#2a6fb0", ms=6, capsize=3, lw=1.4)
    ax.plot([], [], "o", color="#2a6fb0", label="Actual average, each third of passes")

    ax.set_xlim(grid[0], grid[-1])
    ax.set_ylim(0, max(130, float(np.ceil(band[1].max() / 10) * 10)))
    ax.set_xlabel("How far across the pass travels (ft)")
    ax.set_ylabel("Net given away vs his ideal spot (in²)")
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("Expected cost per pass: the wider the pass, the more net he is expected to give away",
                 fontsize=10.5)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def app_json(x, m, loo, est, fit, cal, grid, curves, path=None) -> None:
    path = path or APP_DATA / "expected_cost.json"
    pred = m.predict(grid)
    band = np.percentile(curves, [5, 95], axis=0)
    e = est.set_index("estimate")
    num = lambda k: [round(float(e.loc[k, c]), 1) for c in ("value_in2", "lo90", "hi90")]
    f = fit.set_index("model")
    used, base = f.iloc[0], f.loc["mean gap, no inputs (baseline)"]
    out = {
        "n": int(len(x)), "n_set": int(x.set.sum()), "net_in2": NET_IN2,
        "gap_set": num("gap_when_set_in2"), "gap_not_set": num("gap_when_not_set_in2"),
        "cost_not_set": num("cost_of_not_being_set_in2"),
        "at_ft": {str(ft): {"expected": num(f"expected_gap_at_{ft}ft_in2"), "late": num(f"late_cost_at_{ft}ft_in2")}
                  for ft in AT_FT},
        "mean_late": num("mean_late_cost_per_pass_in2"),
        "fit": {"rmse": round(float(used.rmse_in2), 1), "rmse_base": round(float(base.rmse_in2), 1),
                "rmse_ceiling": round(float(f.iloc[-1].rmse_in2), 1)},
        "thirds": [{"width": round(float(r.mean_width_ft), 2), "n": int(r.n), "expected": round(float(r.expected_in2), 1),
                    "actual": round(float(r.actual_in2), 1)} for r in cal.itertuples()],
        "curve": [[round(float(g), 2), round(float(c), 1), round(float(lo), 1), round(float(hi), 1)]
                  for g, c, lo, hi in zip(grid, pred["expected"], band[0], band[1])],
        "shots": [[sid, round(float(w), 2), int(s), round(float(xg), 1), round(float(lc), 1), round(float(g), 1)]
                  for sid, w, s, xg, lc, g in zip(x.shot_id, x.pass_lateral_ft, x.set, loo["expected"],
                                                  loo["late_cost"], x.gap_in2)],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, separators=(",", ":")))


def main() -> None:
    x = load_inputs()
    w = x[FEATURES[0]].to_numpy(float)
    y = x.set.to_numpy(float)
    gap = x.gap_in2.to_numpy(float)

    m = CostModel(w, y, gap)
    loo = leave_one_out(w, y, gap)
    grid = np.linspace(w.min(), w.max(), 60)
    curves, stats = bootstrap(w, y, gap, grid)

    per_shot = pd.DataFrame({
        "shot_id": x.shot_id,
        "pass_lateral_ft": w.round(2),
        "xready_pct": (100 * loo["p"]).round(1),
        "set_at_release": y.astype(bool),
        "xgap_in2": loo["expected"].round(1),
        "xlate_cost_in2": loo["late_cost"].round(1),
        "gap_in2": gap,
        "gap_vs_expected_in2": (gap - loo["expected"]).round(1),
    })
    per_shot.to_csv(DERIVED / "expected_cost.csv", index=False)

    est = estimates(m, w, y, gap, stats)
    fit = fit_table(gap, loo, y)
    cal = calibration(w, loo, gap)
    slopes = slope_fit(w, y, gap)[1]
    est.round(2).to_csv(METHODS / "expected_cost.csv", index=False)
    fit.round(3).to_csv(METHODS / "expected_cost_fit.csv", index=False)
    cal.round(1).to_csv(METHODS / "expected_cost_calibration.csv", index=False)
    figure(x, m, grid, curves)
    app_json(x, m, loo, est, fit, cal, grid, curves)

    print(f"{len(y)} shots, set on {int(y.sum())}")
    print(est.round(1).to_string(index=False))
    print(fit.round(2).to_string(index=False))
    print(cal.round(1).to_string(index=False))
    print("slope in each state (in² per ft): set %.2f, not set %.2f" % (slopes[1][0], slopes[0][0]))
    print(x.groupby("not_set_reason").gap_in2.agg(["size", "mean"]).round(1))


if __name__ == "__main__":
    main()
