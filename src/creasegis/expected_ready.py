"""Expected ready: how likely he is to be set before the release, given the pass.

A small Bayesian logistic regression on how far across the pass travels
(pass_lateral_ft), the main finding in reports/coach_findings.md.

Two more inputs the goalie does not control were tested and left out:
time from pass to release (pass time plus the shooter's hold) and whether the
shot comes from his blocker side. Neither coefficient is distinguishable from
zero, and with them the model predicts held-out shots worse, so the app uses
pass width alone. Both fits are reported in reports/methods/.

The outcome is set_at_release (Beat-the-Pass margin above zero). Inputs are
standardized and each coefficient gets a Normal(0, 1) prior, the intercept
Normal(0, 2.5). The posterior is summarized with a Laplace approximation
(the mode plus the inverse Hessian), which is close to exact for a model this
small and needs nothing beyond numpy and scipy.

Each shot's expected value comes from a fit on the other 72 shots
(leave-one-out), so no shot helps predict itself. When more practices are
added, the same code refits on all of them and the estimates tighten.

Outputs:
  data/derived/expected_ready.csv          per shot: expected chance, actual, difference
  reports/methods/expected_ready.csv       coefficients with 90% intervals
  reports/methods/expected_ready_fit.csv   leave-one-out accuracy against a no-skill baseline
  reports/figures/expected_ready.png       chance of being set against pass width
  app/data/expected_ready.json             curve, interval, shots and headline numbers for the web app

Run: PYTHONPATH=src python -m creasegis.expected_ready
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import norm

from .load import REPO_ROOT

DERIVED = REPO_ROOT / "data" / "derived"
METHODS = REPO_ROOT / "reports" / "methods"
FIGURES = REPO_ROOT / "reports" / "figures"
APP_DATA = REPO_ROOT / "app" / "data"

FEATURES = ["pass_lateral_ft"]
COMPARE = ["pass_lateral_ft", "time_to_shoot_s", "blocker_side"]   # tested, not used
UNITS = {"pass_lateral_ft": "ft", "time_to_shoot_s": "s", "blocker_side": "blocker vs glove"}
PRIOR_SD = 1.0          # per standardized input
PRIOR_SD_INTERCEPT = 2.5


def build_inputs(r: pd.DataFrame) -> pd.DataFrame:
    x = pd.DataFrame({"shot_id": r.shot_id})
    x["pass_lateral_ft"] = r.pass_lateral_ft
    x["time_to_shoot_s"] = r.pass_time_s + r.hold_time_s
    x["blocker_side"] = (r.goalie_side == "blocker").astype(float)
    x["set"] = r.set_at_release.astype(str).str.lower().eq("true").astype(float)
    return x.dropna().reset_index(drop=True)


class Model:
    """Logistic regression with Normal priors, fit at the posterior mode."""

    def __init__(self, X: np.ndarray, y: np.ndarray):
        self.mu = X.mean(axis=0)
        self.sd = X.std(axis=0)
        Z = np.column_stack([np.ones(len(X)), (X - self.mu) / self.sd])
        prec = np.r_[1 / PRIOR_SD_INTERCEPT**2, np.full(X.shape[1], 1 / PRIOR_SD**2)]

        def nlp(b):
            eta = Z @ b
            return np.sum(np.logaddexp(0, eta) - y * eta) + 0.5 * np.sum(prec * b**2)

        def grad(b):
            return Z.T @ (expit(Z @ b) - y) + prec * b

        b = minimize(nlp, np.zeros(Z.shape[1]), jac=grad, method="BFGS").x
        p = expit(Z @ b)
        hess = Z.T @ (Z * (p * (1 - p))[:, None]) + np.diag(prec)
        self.beta = b
        self.cov = np.linalg.inv(hess)

    def predict(self, X: np.ndarray) -> np.ndarray:
        Z = np.column_stack([np.ones(len(X)), (X - self.mu) / self.sd])
        return expit(Z @ self.beta)


def auc(y: np.ndarray, p: np.ndarray) -> float:
    pos, neg = p[y == 1], p[y == 0]
    return float(((pos[:, None] > neg[None, :]).sum() + 0.5 * (pos[:, None] == neg[None, :]).sum()) / (len(pos) * len(neg)))


def leave_one_out(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    out = np.empty(len(y))
    for i in range(len(y)):
        keep = np.arange(len(y)) != i
        out[i] = Model(X[keep], y[keep]).predict(X[i:i + 1])[0]
    return out


def fit_table(m: Model, features: list[str]) -> pd.DataFrame:
    rows = []
    for j, name in enumerate(["intercept", *features]):
        b, s = m.beta[j], np.sqrt(m.cov[j, j])
        row = {"term": name, "coef_per_sd": b, "sd": s, "lo90": b - 1.645 * s, "hi90": b + 1.645 * s,
               "p_positive": norm.sf(0, loc=b, scale=s)}
        if j:
            per_unit = b / m.sd[j - 1]
            row["unit"] = UNITS[name]
            row["odds_ratio_per_unit"] = np.exp(per_unit)
            row["input_sd"] = m.sd[j - 1]
        rows.append(row)
    return pd.DataFrame(rows)


def accuracy(y: np.ndarray, p_loo: np.ndarray, p_compare: np.ndarray) -> pd.DataFrame:
    base = np.array([(y.sum() - y[i]) / (len(y) - 1) for i in range(len(y))])   # leave-one-out base rate
    eps = 1e-9

    def row(name, p, ranks=True):
        return {"model": name, "auc": auc(y, p) if ranks else 0.5,
                "brier": float(np.mean((p - y) ** 2)),
                "log_loss": float(-np.mean(y * np.log(p + eps) + (1 - y) * np.log(1 - p + eps)))}

    # The base rate ranks every shot the same, so its AUC is 0.5 by definition.
    return pd.DataFrame([row("pass width (used)", p_loo), row("pass width, time to shoot, side (tested)", p_compare),
                         row("base rate (no skill)", base, ranks=False)])


def curve(x: pd.DataFrame, m: Model, n: int = 120, rng=None):
    """Expected chance over the observed pass widths, with a 90% posterior interval."""
    rng = rng if rng is not None else np.random.default_rng(7)
    grid = np.linspace(x.pass_lateral_ft.min(), x.pass_lateral_ft.max(), n)
    X = grid[:, None]
    Z = np.column_stack([np.ones(len(X)), (X - m.mu) / m.sd])
    draws = rng.multivariate_normal(m.beta, m.cov, 4000)
    band = np.percentile(expit(Z @ draws.T), [5, 95], axis=1)
    return grid, m.predict(X), band


def app_json(x: pd.DataFrame, m: Model, p_loo: np.ndarray, coefs: pd.DataFrame, acc: pd.DataFrame, path=None) -> None:
    """Everything the web app's model section draws, in one small file."""
    import json

    path = path or APP_DATA / "expected_ready.json"
    grid, mid, band = curve(x, m, n=60)
    used = coefs[(coefs.model == "pass width (used)") & (coefs.term == "pass_lateral_ft")].iloc[0]
    per_ft = lambda v: float(np.exp(v / used.input_sd))   # per-sd coefficient to odds ratio per foot
    at = lambda ft: round(100 * float(m.predict(np.array([[ft]]))[0]), 1)
    fit = {r.model: {"auc": round(r.auc, 3), "brier": round(r.brier, 3)} for r in acc.itertuples()}
    out = {
        "n": int(len(x)), "n_set": int(x.set.sum()),
        "odds_per_ft": round(per_ft(used.coef_per_sd), 3),
        "odds_per_ft_90": [round(per_ft(used.lo90), 3), round(per_ft(used.hi90), 3)],
        "at_ft": {"5": at(5), "20": at(20)},
        "fit": {"model": fit["pass width (used)"], "tested": fit["pass width, time to shoot, side (tested)"],
                "base": fit["base rate (no skill)"]},
        "curve": [[round(g, 2), round(100 * c, 1), round(100 * lo, 1), round(100 * hi, 1)]
                  for g, c, lo, hi in zip(grid, mid, band[0], band[1])],
        "shots": [[sid, round(float(w), 2), int(s), round(100 * float(p), 1)]
                  for sid, w, s, p in zip(x.shot_id, x.pass_lateral_ft, x.set, p_loo)],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, separators=(",", ":")))


def figure(x: pd.DataFrame, m: Model, path=None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path = path or FIGURES / "expected_ready.png"
    rng = np.random.default_rng(7)
    grid, mid, band = curve(x, m, rng=rng)

    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.fill_between(grid, 100 * band[0], 100 * band[1], color="#2a6fb0", alpha=0.15, lw=0, label="90% interval")
    ax.plot(grid, 100 * mid, color="#2a6fb0", lw=2.2, label="Expected chance he is set")
    jitter = rng.uniform(0, 4, len(x))
    ys = np.where(x.set == 1, 102 + jitter, -2 - jitter)
    ax.scatter(x.pass_lateral_ft, ys, s=20, color=np.where(x.set == 1, "#2a6fb0", "#d64532"),
               alpha=0.75, edgecolor="white", lw=0.4)
    ax.set_ylim(-10, 110)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
    ax.set_xlabel("How far across the pass travels (ft)")
    ax.set_ylabel("Chance he is set before the shot")
    ax.text(grid[-1] + 0.8, 104, "set in time", fontsize=8, color="#2a6fb0", ha="left", va="center", clip_on=False)
    ax.text(grid[-1] + 0.8, -4, "not set", fontsize=8, color="#d64532", ha="left", va="center", clip_on=False)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.legend(frameon=False, fontsize=9, loc="lower left", bbox_to_anchor=(0, 0.1))
    ax.set_title("Expected ready: the wider the pass, the less often he is set in time", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    r = pd.read_csv(DERIVED / "shot_report.csv")
    x = build_inputs(r)
    X = x[FEATURES].to_numpy(float)
    y = x.set.to_numpy(float)

    m = Model(X, y)
    p_loo = leave_one_out(X, y)
    Xc = x[COMPARE].to_numpy(float)
    mc = Model(Xc, y)
    p_compare = leave_one_out(Xc, y)

    per_shot = pd.DataFrame({
        "shot_id": x.shot_id,
        "time_to_shoot_s": x.time_to_shoot_s.round(3),
        "xready_pct": (100 * p_loo).round(1),
        "xready_fit_pct": (100 * m.predict(X)).round(1),
        "set_at_release": y.astype(bool),
        "ready_vs_expected": (y - p_loo).round(3),
    })
    per_shot.to_csv(DERIVED / "expected_ready.csv", index=False)

    coefs = pd.concat([fit_table(m, FEATURES).assign(model="pass width (used)"),
                       fit_table(mc, COMPARE).assign(model="pass width, time to shoot, side (tested)")])
    coefs.round(4).to_csv(METHODS / "expected_ready.csv", index=False)
    acc = accuracy(y, p_loo, p_compare)
    acc.round(4).to_csv(METHODS / "expected_ready_fit.csv", index=False)
    figure(x, m)
    app_json(x, m, p_loo, coefs, acc)

    print(f"{len(y)} shots, set on {int(y.sum())}")
    print(coefs.round(3).to_string(index=False))
    print(acc.round(3).to_string(index=False))
    bins = pd.qcut(p_loo, 3, labels=["low", "mid", "high"])
    print(pd.DataFrame({"expected": p_loo, "actual": y}).groupby(bins, observed=True).mean().round(2))


if __name__ == "__main__":
    main()
