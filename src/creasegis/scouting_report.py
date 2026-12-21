"""One-page scouting report for the goalie coach.

Usage:  python -m creasegis.scouting_report      (after python -m creasegis.coach_report)
Writes reports/scouting_report.html and, if Playwright is installed,
reports/scouting_report.pdf (US Letter, one page).

Every number is computed from data/derived/shot_report.csv and
reports/methods/finding_tests.csv, and the clip lists come from the coach views
in sql/02_coach.sql. The priorities and drills are written for this goalie from
reports/coach_findings.md.
"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .coach_figures import draw_rink
from .load import REPO_ROOT
from .warehouse import add_derived, connect

DERIVED = REPO_ROOT / "data" / "derived"
REPORTS = REPO_ROOT / "reports"
NET_IN2 = 3456
BLOCKER_IN2 = 8 * 15
HOT, COLD, NS = "#d4510f", "#1f5f9e", "#c3ccd6"


def _test(t: pd.DataFrame, measure: str) -> pd.Series:
    return t[t.measure == measure].iloc[0]


def sql_numbers() -> dict:
    """Clip lists and failure modes from the coach views in DuckDB."""
    con = connect()
    add_derived(con)
    short = lambda view: ", ".join(r[0].split("_")[-1]
                                   for r in con.execute(f"SELECT shot_id FROM {view} LIMIT 3").fetchall())
    ps = con.execute("SELECT * FROM pass_summary").df().set_index("pass")
    out = {
        "clips_moving": short("clips_still_moving"),
        "clips_slide": short("clips_over_slide"),
        "clips_deep": short("clips_blocker_deep"),
        "wide_moving": int(ps.loc["15+ ft across", "still_moving"]),
        "wide_off": int(ps.loc["15+ ft across", "off_angle"]),
        "short_moving": int(ps.loc["under 15 ft", "still_moving"]),
    }
    con.close()
    return out


def budget_numbers() -> dict:
    """Read time and push efficiency from time_budget.py, if it has run."""
    path = DERIVED / "time_budget.csv"
    if not path.exists():
        return {"read_long": np.nan, "read_short": np.nan, "push_eff": np.nan}
    tb = pd.read_csv(path)
    return {"read_long": tb.read_s[tb.wide_pass].mean(), "read_short": tb.read_s[~tb.wide_pass].mean(),
            "push_eff": tb.push_efficiency.median()}


def check_numbers() -> dict:
    """Short side, push vs stop and patience from coach_checks.py, if it has run."""
    path = REPORTS / "methods" / "coach_checks.csv"
    keys = {
        "short_open": "short-side net opened (in²), reps >1 degree past the line",
        "far_closed": "far-side net closed (in², negative = covered), same reps",
        "hard_extra": "inches past the line, top two thirds minus softest third",
        "down_at_release": "down_at_release",
        "drop_s": "drop_after_release_s",
    }
    if not path.exists():
        return {k: np.nan for k in keys}
    c = pd.read_csv(path).set_index("measure").value
    return {k: c.get(m, np.nan) for k, m in keys.items()}


def numbers() -> dict:
    """All values quoted on the page."""
    d = pd.read_csv(DERIVED / "shot_report.csv")
    t = pd.read_csv(REPORTS / "methods" / "finding_tests.csv")
    wide = d.wide_pass.astype(bool)
    set_ = d.set_at_release.astype(bool)

    # Over-slide: offset past the puck line toward the far post, each side
    # weighted equally so a common left-right tracking offset cancels out.
    far = -d.angle_offset_short_ft * 12
    sides = [far[d.goalie_side == s].to_numpy() for s in ("glove", "blocker")]
    rng = np.random.default_rng(207)
    boot = [np.mean([rng.choice(x, len(x)).mean() for x in sides]) for _ in range(2000)]
    big = d.angle_off_deg > 1

    depth = _test(t, "depth_line_ft, glove side (OLS, distance and angle held fixed)")
    depth_cost = _test(t, "gap_depth_pct: blocker side vs glove side")
    return {
        "n": len(d),
        "set_n": int(set_.sum()),
        "wide_set": set_[wide].mean(),
        "short_set": set_[~wide].mean(),
        "n_wide": int(wide.sum()),
        "wide_p": _test(t, "set_at_release: pass >= 15 ft across vs shorter").p,
        "per_ft": -_test(t, "btp_margin_s per ft of pass width (OLS, one-timer held fixed)")["diff"],
        "gap_in2": d.gap_in2.mean(),
        "angle_in2": (d.gap_angle_pct / 100 * NET_IN2).mean(),
        "moving_gap": d.gap_in2[d.not_set_reason == "still moving"].mean(),
        "set_gap": d.gap_in2[set_].mean(),
        "slide_in": np.mean([x.mean() for x in sides]),
        "slide_lo": np.percentile(boot, 2.5),
        "slide_hi": np.percentile(boot, 97.5),
        "big_n": int(big.sum()),
        "big_far": int((big & (far > 0)).sum()),
        "depth_in": depth["diff"] * 12,
        "side_cost": depth_cost["diff"] / 100 * NET_IN2,
        "move_eff": d.move_efficiency.mean(),
        "single_push": int((d.n_pushes == 1).sum()),
        "square_med": d.square_off_deg.abs().median(),
        "late_cluster": int((d.late_s_cluster == "hot").sum()),
        "late_cluster_inner": int(((d.late_s_cluster == "hot") & (d.rink_zone == "inner slot")).sum()),
        **sql_numbers(),
        **budget_numbers(),
        **check_numbers(),
    }


def pass_map(path=REPORTS / "figures" / "report_pass_map.svg") -> None:
    """Single-panel Gi* map: where the pass beats him."""
    hs = pd.read_csv(DERIVED / "hotspots_v2.csv")
    plt.rcParams["svg.hashsalt"] = "crease-gis"           # stable element ids between runs
    fig, ax = plt.subplots(figsize=(4.4, 3.3))
    draw_rink(ax)
    style = {"ns": (NS, "not significant"), "cold": (COLD, "set early (cold spot)"),
             "hot": (HOT, "pass beats him (hot spot)")}
    for kind in ("ns", "cold", "hot"):
        s = hs[hs.late_s_cluster == kind]
        color, label = style[kind]
        ax.scatter(-s.release_y, s.release_x, s=18 + 10 * s.late_s_gi_z.abs(), color=color,
                   edgecolor="white", lw=0.5, zorder=3, label=label)
    ax.set_xlim(-32, 32)
    ax.set_ylim(52, 93)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.13), ncol=3, fontsize=6.5, frameon=False,
              handletextpad=0.2, columnspacing=1.0)
    fig.subplots_adjust(0, 0.06, 1, 1)
    fig.savefig(path, metadata={"Date": None})   # no timestamp, so re-runs don't change the file
    plt.close(fig)


def ghost_strip(src=REPORTS / "figures" / "ghost_comparison.png",
                dst=REPORTS / "figures" / "report_ghost.png") -> None:
    """Crop the ghost figure to its panels and panel titles (the page caption explains the colours)."""
    from PIL import Image
    im = Image.open(src)
    ink = np.where((np.asarray(im.convert("L")) < 240).any(axis=1))[0]
    gaps = np.where(np.diff(ink) > 8)[0]
    bands = np.split(ink, gaps + 1)          # suptitle, panel titles, panels, legend
    top, bottom = bands[1][0] - 6, bands[2][-1] + 6
    im.crop((0, top, im.width, bottom)).save(dst)


def html(n: dict) -> str:
    pct = lambda x: f"{100 * x:.0f}%"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Scouting report: goalie P0001, Beat the Pass</title>
<style>
  /* Archivo ships with the report (reports/fonts, SIL Open Font License) so the PDF renders the same offline. */
  @font-face {{ font-family: 'Archivo'; font-style: normal; font-weight: 100 900; font-stretch: 62% 125%;
    src: url(fonts/archivo-latin.woff2) format('woff2-variations'); }}
  @page {{ size: Letter; margin: 0.45in 0.5in; }}
  :root {{ --ink: #14213d; --ink-2: #3d4b61; --muted: #627187; --rule: #d5dde6; --red: #c8102e; --hot: {HOT}; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; color: var(--ink); font: 400 9pt/1.38 'Archivo', 'Helvetica Neue', Arial, sans-serif;
         font-variant-numeric: tabular-nums; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-end;
           border-top: 4px solid var(--red); padding-top: 8px; }}
  h1 {{ font: 700 17pt/1.1 'Archivo'; font-stretch: 80%; margin: 0; }}
  .sub {{ color: var(--muted); margin-top: 2px; }}
  .tag {{ font: 700 10pt 'Archivo'; font-stretch: 80%; color: var(--red); text-align: right; }}
  .tag span {{ display: block; font-weight: 400; color: var(--muted); font-size: 8pt; }}
  .box {{ display: grid; grid-template-columns: repeat(4, 1fr); border-top: 2px solid var(--ink);
         border-bottom: 1px solid var(--rule); margin: 10px 0 12px; }}
  .box div {{ padding: 6px 10px 7px; border-left: 1px solid var(--rule); }}
  .box div:first-child {{ border-left: 0; padding-left: 0; }}
  .box b {{ display: block; font: 600 15pt/1.15 'Archivo'; font-stretch: 85%; }}
  .box small {{ color: var(--ink-2); font-size: 7.8pt; }}
  .cols {{ display: grid; grid-template-columns: 1.45fr 1fr; gap: 18px; }}
  h2 {{ font: 700 8pt 'Archivo'; letter-spacing: .06em; text-transform: uppercase; color: var(--muted);
       margin: 0 0 6px; }}
  ol {{ margin: 0; padding: 0; list-style: none; counter-reset: p; }}
  ol li {{ counter-increment: p; position: relative; padding: 0 0 9px 22px; margin-bottom: 9px;
          border-bottom: 1px solid var(--rule); }}
  ol li:last-child {{ border-bottom: 0; margin-bottom: 0; }}
  ol li::before {{ content: counter(p); position: absolute; left: 0; top: 0; font: 700 11pt/1.2 'Archivo';
                  color: var(--red); }}
  h3 {{ font: 700 10.5pt/1.25 'Archivo'; margin: 0 0 3px; }}
  p {{ margin: 0 0 3px; }}
  .meta {{ color: var(--ink-2); }}
  .meta b {{ color: var(--ink); font-weight: 600; }}
  figure {{ margin: 0; }}
  figure img {{ width: 100%; display: block; }}
  figcaption {{ color: var(--ink-2); font-size: 7.8pt; margin-top: 2px; }}
  .fine {{ margin-top: 10px; }}
  .fine ul {{ margin: 0; padding-left: 14px; }}
  .fine li {{ margin-bottom: 2px; }}
  .ghost {{ margin-top: 12px; border-top: 1px solid var(--rule); padding-top: 8px; }}
  footer {{ margin-top: 8px; padding-top: 6px; border-top: 1px solid var(--rule); color: var(--muted);
           font-size: 7pt; line-height: 1.4; }}
  a {{ color: inherit; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>Scouting report: goalie P0001</h1>
    <div class="sub">Practice, 6 Aug 2026. {n['n']} shots from the slot off a pass from below the goal line.</div>
  </div>
  <div class="tag">Beat the Pass<span>Crease GIS</span></div>
</header>

<section class="box">
  <div><b>{n['set_n']} of {n['n']}</b><small>set before the release</small></div>
  <div><b>{pct(n['wide_set'])} vs {pct(n['short_set'])}</b><small>set on passes 15+ ft across vs shorter</small></div>
  <div><b>{n['gap_in2']:.0f} in²</b><small>net given away per shot, {n['angle_in2']:.0f} of it on the angle</small></div>
  <div><b>{n['slide_in']:.1f} in</b><small>average stop past the angle line, far-post side</small></div>
</section>

<div class="cols">
  <section>
    <h2>Priorities</h2>
    <ol>
      <li>
        <h3>Beat the long pass into the slot</h3>
        <p>On passes 15 ft or more across he is set at the release on {pct(n['wide_set'])} of reps ({n['n_wide']} reps),
        against {pct(n['short_set'])} on shorter passes (p = {n['wide_p']:.3f}). Those misses split between still sliding
        at the release ({n['wide_moving']}) and stopping past the line ({n['wide_off']}); on shorter passes he is still
        moving on only {n['short_moving']}. It isn't the read ({n['read_long']:.2f} s vs {n['read_short']:.2f} s on shorter
        passes): his push runs at {pct(n['push_eff'])} of his best. Still sliding at the release, he gives away
        {n['moving_gap']:.0f} in² against {n['set_gap']:.0f} in² when set.</p>
        <p class="meta"><b>Watch:</b> {n['clips_moving']}. <b>Drill:</b> corner-to-slot T-push. Shooter between the dots
        18 to 22 ft out, goalie sealed on the post. One full push to the shooter's line and a clean stop on it
        before the puck arrives. Target: 7 of 10.</p>
      </li>
      <li>
        <h3>Stop on the line: sliding past it opens the short side</h3>
        <p>He stops {n['slide_in']:.1f} in past the line toward
        the far post on average (95% CI {n['slide_lo']:.1f} to {n['slide_hi']:.1f} in), and {n['big_far']} of his
        {n['big_n']} reps more than 1 degree off went past it, opening {n['short_open'] / BLOCKER_IN2:.1f} blocker
        faces (8 x 15 in) of short side. Harder pushes slide {n['hard_extra']:.1f} in further.</p>
        <p class="meta"><b>Watch:</b> {n['clips_slide']}. <b>Drill:</b> angle line with a hard stop. Tape or laser line
        from a shooter spot to the centre of the net; stop with the belly button on the line and the lead edge
        driven in. Standard: within 1 degree, about 4 in at the hips, at full push speed.</p>
      </li>
      <li>
        <h3>Ask about his depth on the blocker side</h3>
        <p>For the same look he plays {n['depth_in']:.0f} in closer to his goal line on the blocker side, worth
        {n['side_cost']:.0f} in² of net per shot. Deeper on plays from below the goal line can be a choice.</p>
        <p class="meta"><b>Watch:</b> {n['clips_deep']}. <b>If not:</b> mirror pushes with a depth dot at his
        glove-side spot. Side and first half of practice are the same thing here.</p>
      </li>
    </ol>
  </section>

  <section>
    <h2>Where the pass beats him</h2>
    <figure>
      <img src="figures/report_pass_map.svg" alt="Shot map of release points coloured by Getis-Ord hot spots of lateness">
      <figcaption>Each dot is a shot's release point, net at the top. {n['late_cluster']} reps form a
      significant late cluster (Getis-Ord Gi*, p &lt; .05), {n['late_cluster_inner']} of them in the inner slot.</figcaption>
    </figure>
    <div class="fine">
      <h2>Holding up</h2>
      <ul>
        <li>Routes: {n['single_push']} of {n['n']} reps are one push, and his hip path is {pct(n['move_eff'])} direct.</li>
        <li>Squareness: shoulders a median {n['square_med']:.0f} degrees inside the shooter.</li>
        <li>Patient: knees down at the release on {n['down_at_release']:.0f} of {n['n']} reps.</li>
        <li>No drop-off over the practice once shot side and mix are accounted for.</li>
      </ul>
    </div>
  </section>
</div>

<section class="ghost">
  <h2>What the shooter sees</h2>
  <figure>
    <img src="figures/report_ghost.png" alt="Shooter's view at release for three shots, with his body, his ideal position and the net he leaves open">
    <figcaption>Grey: his body at release. Dashed: the same body and stance on the angle line at his usual depth.
    Red: net he leaves open that the dashed position covers.</figcaption>
  </figure>
</section>

<footer>
  How it works: 3D goalie pose and puck tracking at 60 Hz. Net open is measured with a viewshed from the puck at
  release; "set" means hips under 3 ft/s and within 1 degree of the angle line until the shot. One goalie, one practice drill (no screens, rebounds or back door), no goal or save outcomes. Equipment sizes are assumed; rankings hold when they change by 20%.
  Full method and every rep: github.com/mtnnguyen/crease-gis.
  Data: Sport Performance Lab Open Data (CC BY-NC-SA 4.0), Stathletes Big Data Cup 2027. Not endorsed by SPL or Stathletes.
</footer>
</body>
</html>
"""


def render_pdf(html_path, pdf_path, route=None) -> bool:
    """Print the page to PDF with headless Chromium. Returns False if Playwright isn't installed."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        if route:
            page.route("**/*", route)
        page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        page.pdf(path=str(pdf_path), format="Letter", print_background=True, prefer_css_page_size=True)
        browser.close()
    return True


def main(route=None) -> None:
    n = numbers()
    pass_map()
    ghost_strip()
    out = REPORTS / "scouting_report.html"
    out.write_text(html(n))
    pdf = REPORTS / "scouting_report.pdf"
    print("wrote", out, "and", pdf if render_pdf(out, pdf, route) else "(no PDF: pip install playwright)")


if __name__ == "__main__":
    main()
