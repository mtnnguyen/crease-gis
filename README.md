# Crease GIS

**Applying GIS methods (viewsheds, isochrones and hot-spot statistics) to goaltending, to give coaches a map of where their goalie is exposed and late.**

Built for the Stathletes Big Data Cup 2027 using 3D goalie pose and puck tracking from the Sport Performance Lab.

> Work in progress. Full write-up coming.

## Quick start
```bash
pip install -r requirements.txt
PYTHONPATH=src python -m creasegis.fetch_data  # downloads the SPL tracking data (~50 MB) into data/raw/
PYTHONPATH=src python -m creasegis.warehouse   # builds data/crease.duckdb
PYTHONPATH=src python -m creasegis.coach_report  # Beat the Pass report (after viewshed, reachability, readiness)
```

## Repository layout
| Path | What it is |
|---|---|
| `src/creasegis/load.py` | Loads the 81 shot JSON files into tidy tables |
| `src/creasegis/events.py` | Detects reception, release and the 3D shot line for each shot |
| `src/creasegis/positioning.py` | Positioning Gap: net given away vs an "ideal self" ghost, split into angle, square and depth |
| `src/creasegis/beat_the_pass.py` | Beat-the-Pass timing (set before the release?), move pattern and Shot Threat |
| `src/creasegis/coach_report.py` | Builds `data/derived/shot_report.csv`, hot spots v2, reliability checks and figures |
| `reports/coach_findings.md` | Findings and drills for the goalie coach |
| `sql/` | DuckDB views: goalie centre, stance, release snapshot, segment lengths |
| `data/raw/` | SPL tracking data, downloaded by `fetch_data` (not committed) |
| `app/` | Coach web app (static site): shot map, 3D replay, shooter's view |

## Coach app
A static site in `app/` with no build step. Open it locally with:
```bash
cd app && python -m http.server 8000   # then visit http://localhost:8000
```
Regenerate `app/data/` after the analysis CSVs change. It reads `data/derived/shot_report.csv` when present and falls back to the earlier per-module CSVs:
```bash
PYTHONPATH=src python -m creasegis.export_app
```
Deploy on Vercel: import the repo, set the root directory to `app/`, framework preset "Other", no build command.

Keyboard: space plays or pauses, left and right arrows step frames, j and k move to the next or previous shot.

## Data
Data © Sport Performance Lab, CC BY-NC-SA 4.0. See [DATA_LICENSE.md](DATA_LICENSE.md).
