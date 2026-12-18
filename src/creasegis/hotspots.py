"""Weakness Map: Getis-Ord Gi* hot-spot analysis of shooter locations.

GIS analysts use Gi* to find statistically significant clusters of high (or
low) values, e.g. crime hot spots. Here each "location" is a shooter's release
point on the ice, and the value attached to it is how bad that shot was for
the goalie:

- exposed_net_pct   : % of net visible to the shooter at release (viewshed)
- time_pressure_s   : negative Reaction Margin (higher = less time to react)
- unreadiness       : 100 - Readiness score (higher = less set at release)

A significant hot spot (Gi* z > 1.96, permutation p < 0.05) means shots from
that area of the ice are consistently worse for the goalie than his average,
more than chance clustering would produce.

Spatial weights: k-nearest neighbours (k=6, row-standardised, self included
as Gi* requires). With 73 points spread over two sides of the slot, k=6 keeps
neighbourhoods local (~2-4 ft) while giving each test enough points.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from esda.getisord import G_Local
from libpysal.weights import KNN

from .load import REPO_ROOT

DERIVED = REPO_ROOT / "data" / "derived"
FIG_DIR = REPO_ROOT / "reports" / "figures"
K = 6
PERMUTATIONS = 999
SEED = 207

METRICS = {
    "exposed_net_pct": "Exposed net at release (%)",
    "time_pressure_s": "Time pressure (−Reaction Margin, s)",
    "unreadiness": "Not set at release (100 − Readiness)",
}


def load_metrics() -> pd.DataFrame:
    v = pd.read_csv(DERIVED / "viewshed_release.csv")
    r = pd.read_csv(DERIVED / "reachability.csv")[["shot_id", "reaction_margin_s", "difficulty_if_on_net"]
                                                   if "difficulty_if_on_net" in pd.read_csv(DERIVED / "reachability.csv", nrows=0).columns
                                                   else ["shot_id", "reaction_margin_s"]]
    d = pd.read_csv(DERIVED / "readiness.csv")[["shot_id", "readiness"]]
    df = v[["shot_id", "release_x", "release_y", "shooter_side", "shot_distance_ft",
            "shot_angle_deg", "on_net", "exposed_net_pct"]].merge(r, on="shot_id").merge(d, on="shot_id")
    df["time_pressure_s"] = -df["reaction_margin_s"]
    df["unreadiness"] = 100 - df["readiness"]
    return df


def nonneg(values) -> np.ndarray:
    """Shift values so the smallest is 0.

    esda's Gi* divides by the sum of the values, so a variable that sums to a
    negative number (e.g. -Reaction Margin) gets its hot and cold labels
    swapped. The z-score is unchanged by a shift once the sum is positive.
    """
    y = np.asarray(values, dtype=float)
    return y - y.min()


def gi_star(df: pd.DataFrame) -> pd.DataFrame:
    coords = df[["release_x", "release_y"]].to_numpy()
    w = KNN.from_array(coords, k=K)
    w.transform = "r"
    out = df.copy()
    for col in METRICS:
        g = G_Local(nonneg(df[col]), w, star=True, permutations=PERMUTATIONS, seed=SEED)
        out[f"{col}_gi_z"] = g.Zs
        out[f"{col}_gi_p"] = g.p_sim
        out[f"{col}_cluster"] = np.select(
            [(g.p_sim < 0.05) & (g.Zs > 0), (g.p_sim < 0.05) & (g.Zs < 0)], ["hot", "cold"], "ns")
    return out


def zone_summary(res: pd.DataFrame) -> pd.DataFrame:
    """Coach-readable summary: where are the hot spots, and how much worse are they?"""
    rows = []
    for col, label in METRICS.items():
        for kind in ["hot", "cold"]:
            sub = res[res[f"{col}_cluster"] == kind]
            if sub.empty:
                continue
            rows.append({
                "metric": label, "cluster": kind, "n_shots": len(sub),
                "mean_value": sub[col].mean(), "session_mean": res[col].mean(),
                "mean_distance_ft": sub.shot_distance_ft.mean(), "mean_angle_deg": sub.shot_angle_deg.mean(),
                "sides": ", ".join(f"{s}: {n}" for s, n in sub.shooter_side.value_counts().items()),
            })
    return pd.DataFrame(rows)


def plot(res: pd.DataFrame, path=FIG_DIR / "weakness_map.png") -> None:
    import matplotlib.pyplot as plt
    from matplotlib.patches import Arc, Rectangle

    fig, axes = plt.subplots(1, 3, figsize=(16, 6.2), sharey=True)
    colors = {"hot": "#c0392b", "cold": "#2e6fb5", "ns": "#b8bcc4"}
    for ax, (col, label) in zip(axes, METRICS.items()):
        # half-rink furniture: goal line, crease, net, faceoff dots
        ax.axvline(89, color="#c0392b", lw=1)
        ax.add_patch(Rectangle((89, -3), 3.3, 6, fill=False, color="#555", lw=1.2))
        ax.add_patch(Arc((89, 0), 12, 12, theta1=90, theta2=270, color="#2e6fb5", lw=1))
        for fy in (-22, 22):
            ax.plot(69, fy, "o", color="#c0392b", ms=5)
            ax.add_patch(Arc((69, fy), 30, 30, color="#c0392b", lw=0.6, alpha=0.5))
        for kind in ["ns", "cold", "hot"]:
            s = res[res[f"{col}_cluster"] == kind]
            ax.scatter(s.release_x, s.release_y, s=28 + 22 * s[f"{col}_gi_z"].abs(), c=colors[kind],
                       edgecolor="white", lw=0.6, zorder=3,
                       label={"hot": "Hot spot (worse, p<.05)", "cold": "Cold spot (better, p<.05)",
                              "ns": "Not significant"}[kind])
        ax.set_title(label, fontsize=11)
        ax.set_xlim(50, 94)
        ax.set_ylim(-30, 30)
        ax.set_aspect("equal")
        ax.set_xlabel("x (ft)  →  net")
        for sp in ["top", "right"]:
            ax.spines[sp].set_visible(False)
    axes[0].set_ylabel("y (ft)")
    axes[0].legend(loc="lower left", fontsize=8, frameon=False)
    fig.suptitle("Weakness Map: Getis-Ord Gi* hot spots of shooter release locations "
                 f"(k={K} nearest neighbours, {PERMUTATIONS} permutations)", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main() -> None:
    res = gi_star(load_metrics())
    res.to_csv(DERIVED / "hotspots.csv", index=False)
    summary = zone_summary(res)
    summary.to_csv(DERIVED / "hotspot_summary.csv", index=False)
    plot(res)
    pd.set_option("display.width", 200)
    print(summary.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
