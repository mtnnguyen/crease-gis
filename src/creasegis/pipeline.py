"""Run the whole analysis in order, from raw tracking data to the app data.

Usage:  python -m creasegis.pipeline            (from the repo root, with src on PYTHONPATH)
        python -m creasegis.pipeline --from hotspots   (resume from a step)

Downloads the SPL data first if data/raw/ is empty.
"""
from __future__ import annotations

import argparse
import runpy
import time

from .load import shot_files

STEPS = [
    "warehouse",            # DuckDB tables and SQL views
    "viewshed",             # net open at release, from the puck's point of view
    "viewshed_plots",
    "reachability_report",  # isochrones, Reaction Margin
    "quality",              # tracking glitch audit, clean-frame mask
    "readiness",            # Set-at-Release score
    "fatigue",              # within-practice change, adjusted for shot mix
    "hotspots",             # Getis-Ord Gi* weakness map (v1 metrics)
    "coach_report",         # positioning gap, Beat the Pass, hot spots v2, findings tests
    "robustness",           # robustness checks on the findings
    "time_budget",          # read, push and settle time; push efficiency vs his best
    "in_time",              # puck clock against his clock: could he get there in time?
    "coach_checks",         # push vs stop, short side, going down early
    "expected_ready",       # chance he is set in time given the pass width
    "expected_cost",        # net a pass is expected to cost him, against what it did
    "shots_needed",         # how sure each number is, and how many shots it takes
    "time_split",           # do early-practice findings hold in the late shots?
    "eyes_and_slide",       # does his head lead the push; where shots go when he's late
    "practice_trend",       # change over the practice, pass width held fixed
    "own_best",             # each rep against his best on the most similar passes
    "goals",                # open net turned into a scoring chance
    "benchmarks",           # his numbers next to published research
    "scouting_report",      # one-page PDF for the coach
    "export_app",           # JSON for the web app
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", choices=STEPS, default=STEPS[0])
    args = ap.parse_args()
    if not shot_files():
        runpy.run_module("creasegis.fetch_data", run_name="__main__")
    for step in STEPS[STEPS.index(args.start):]:
        t0 = time.time()
        print(f"--- {step}")
        runpy.run_module(f"creasegis.{step}", run_name="__main__")
        print(f"    {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
