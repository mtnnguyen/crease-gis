"""Build the DuckDB warehouse: raw tables + SQL views.

Usage:  python -m creasegis.warehouse      (from repo root, with src on PYTHONPATH)
Output: data/crease.duckdb

sql/01_*.sql runs on the raw tracking tables. sql/02_*.sql runs on the per-shot
results once coach_report.py has written data/derived/shot_report.csv
(add_derived loads them).
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from .events import detect_all
from .load import REPO_ROOT, load_all

DB_PATH = REPO_ROOT / "data" / "crease.duckdb"
SQL_DIR = REPO_ROOT / "sql"
SHOT_REPORT = REPO_ROOT / "data" / "derived" / "shot_report.csv"


def build(db_path: Path = DB_PATH) -> duckdb.DuckDBPyConnection:
    shots, frames, joints = load_all()
    events = detect_all(frames)
    db_path.unlink(missing_ok=True)
    con = duckdb.connect(str(db_path))
    for name, df in [("shots", shots), ("frames", frames), ("joints", joints), ("shot_events", events)]:
        con.register("df_tmp", df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM df_tmp")
        con.unregister("df_tmp")
    for sql_file in sorted(SQL_DIR.glob("01_*.sql")):
        con.execute(sql_file.read_text())
    add_derived(con)
    return con


def add_derived(con: duckdb.DuckDBPyConnection) -> bool:
    """Load shot_report.csv (if it exists yet) and create the coach views on it."""
    if not SHOT_REPORT.exists():
        return False
    con.register("df_tmp", pd.read_csv(SHOT_REPORT))
    con.execute("CREATE OR REPLACE TABLE shot_report AS SELECT * FROM df_tmp")
    con.unregister("df_tmp")
    for sql_file in sorted(SQL_DIR.glob("02_*.sql")):
        con.execute(sql_file.read_text())
    return True


def connect(db_path: Path = DB_PATH) -> duckdb.DuckDBPyConnection:
    if not db_path.exists():
        return build(db_path)
    return duckdb.connect(str(db_path))


if __name__ == "__main__":
    con = build()
    for t in ["shots", "frames", "joints", "shot_events"]:
        print(t, con.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
    print(con.execute("SELECT shooter_side, count(*), round(avg(speed_fps),1), round(avg(shot_distance_ft),1) "
                      "FROM release_snapshot GROUP BY 1").fetchall())
