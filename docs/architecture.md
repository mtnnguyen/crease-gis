# How the repo is organized

The project runs in one direction: raw tracking data goes in at one end, and a scouting report and a web app come out the other. Each layer only reads what the layer before it wrote, so any step can be rerun on its own.

```
SPL Open Data (GitHub)
        |
        v
data/raw/                  raw shot files, downloaded, not committed
        |
        v
src/creasegis/             Python pipeline, run in order by pipeline.py
  ingest      fetch_data, load, events, warehouse
  analysis    quality, tracks, viewshed, positioning, beat_the_pass,
              reachability, hotspots, readiness, fatigue, time_budget, robustness,
              expected_ready, expected_cost, shots_needed, time_split, eyes_and_slide, practice_trend, own_best, goals,
              benchmarks
  reporting   coach_report, coach_figures, viewshed_plots, reachability_report,
              scouting_report
  export      export_app
        |
        +--> data/derived/     one CSV per analysis step, per shot
        +--> reports/          findings, methods notes, figures, the PDF
        +--> data/crease.duckdb  (local) tables plus the views in sql/
        |
        v
app/data/                  JSON the web app reads, written by export_app (expected_ready.json and expected_cost.json by the two model steps, eyes_and_slide.json by that step, practice.json by practice_trend, own_best.json by own_best, shots_needed.json by shots_needed, benchmarks.json by benchmarks)
        |
        v
app/                       static web app, no build step
```

## Python pipeline

`src/creasegis/pipeline.py` lists the steps in the order they run. Every module also runs on its own with `python -m creasegis.<module>`, and reads only files that earlier steps wrote to `data/derived/`. Shared code (loading, events, geometry of the net) sits in the ingest modules, and nothing in the ingest layer imports from analysis or reporting.

| Layer | Modules | Writes |
|---|---|---|
| Ingest | `fetch_data`, `load`, `events`, `warehouse` | `data/raw/`, DuckDB tables |
| Analysis | `quality`, `tracks` (cleaned goalie paths), `viewshed`, `positioning`, `beat_the_pass`, `reachability`, `hotspots`, `readiness`, `fatigue`, `time_budget`, `robustness`, `expected_ready` and `expected_cost` (models), `shots_needed`, `time_split`, `eyes_and_slide`, `practice_trend`, `own_best`, `goals`, `benchmarks` (his numbers next to published ones) | `data/derived/*.csv`, `reports/methods/*.csv` |
| Reporting | `coach_report`, `coach_figures`, `viewshed_plots`, `reachability_report`, `scouting_report` | `data/derived/shot_report.csv`, `reports/` |
| Export | `export_app` | `app/data/` |

## SQL

`sql/01_views.sql` builds views over the raw frames (goalie centre, stance, release snapshots). `sql/02_coach.sql` builds the coach views on the per-shot results: set rate by pass width, how each rep ended, and the clip lists used in the scouting report.

## Web app

`app/` is plain HTML, CSS and ES modules, served as static files.

| Path | Job |
|---|---|
| `index.html` | Page structure |
| `css/app.css` | All styles, with the colour palette at the top |
| `js/app.js` | Entry point: page state, takeaways, filters, the selected shot |
| `js/core/data.js` | Loading the JSON, metric definitions, formatting, colour scale |
| `js/views/icemap.js` | Shot map on the rink |
| `js/views/replay3d.js` | 3D replay (three.js): rink, net, puck, cameras, playback |
| `js/views/goalie.js` | The goalie in full gear, fitted to the tracked joints and sized like the net-open analysis (also drawn see-through for the ideal-position ghost and, in amber, for his best rep on a similar pass) |
| `js/views/skater.js` | The shooter, animated from the puck's path (he wasn't tracked): skates in, takes the pass, carries at the measured speed, shoots (one-timer, snap or wrist shot, by how long he held the puck) and drifts on |
| `js/views/shooterview.js` | The net as the shooter saw it |
| `data/` | Output of `export_app`; regenerate rather than edit by hand |

The views only draw what they are given. They don't fetch data or hold page state, so `app.js` is the one place that decides what is selected and shown.

## Deployment

`vercel.json` serves `app/` as a static site with no build step, and `.vercelignore` keeps the Python side out of the upload. Every push to `main` redeploys https://crease-gis.vercel.app.
