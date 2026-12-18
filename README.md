# Crease GIS

**Applying GIS methods (viewsheds, isochrones and hot-spot statistics) to goaltending, to give coaches a map of where their goalie is exposed and late.**

Built for the Stathletes Big Data Cup 2027 using 3D goalie pose and puck tracking from the Sport Performance Lab.

> Work in progress. Full write-up coming.

## Quick start
```bash
pip install -r requirements.txt
PYTHONPATH=src python -m creasegis.fetch_data  # downloads the SPL tracking data (~50 MB) into data/raw/
PYTHONPATH=src python -m creasegis.warehouse   # builds data/crease.duckdb
```

## Repository layout
| Path | What it is |
|---|---|
| `src/creasegis/load.py` | Loads the 81 shot JSON files into tidy tables |
| `src/creasegis/events.py` | Detects reception, release and the 3D shot line for each shot |
| `sql/` | DuckDB views: goalie centre, stance, release snapshot, segment lengths |
| `data/raw/` | SPL tracking data, downloaded by `fetch_data` (not committed) |

## Data
Data © Sport Performance Lab, CC BY-NC-SA 4.0. See [DATA_LICENSE.md](DATA_LICENSE.md).
