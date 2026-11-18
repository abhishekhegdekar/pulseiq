"""Where the app, the API and the checks read data from (Task 17).

Two sources, same names, same SQL:
  warehouse   the local DuckDB file (pulseiq.duckdb) built by python run_pipeline.py - internal, full detail
  published   the public release in data/published/*.parquet, made by python -m pipeline.publish - what the live
              dashboard and API serve. Each file becomes a view with its original name (metrics.m01_headcount ...),
              so every page query works unchanged.

Choice (setting PULSEIQ_DATA_SOURCE, from the environment or the host's secret store):
  auto (default)  warehouse if the file exists, else published   -> a laptop uses the warehouse, the host the release
  warehouse | published   force one (use published locally to see exactly what the live site shows)

Only metrics.* and dq.* can be read: the same guard as the dashboard (dashboard/db.py).
"""
import json
import os
import re
from pathlib import Path

import duckdb
import pandas as pd

from pipeline.config import DB_PATH, PUBLISHED_DIR

ALLOWED_SCHEMAS = {"metrics", "dq"}


def setting() -> str:
    return os.environ.get("PULSEIQ_DATA_SOURCE", "auto").strip().lower()


def source(db_path: Path = DB_PATH, published_dir: Path = PUBLISHED_DIR) -> str:
    s = setting()
    if s in ("warehouse", "published"):
        return s
    if db_path.exists():
        return "warehouse"
    if (published_dir / "manifest.json").exists():
        return "published"
    return "none"


def connect(src: str = None, db_path: Path = DB_PATH, published_dir: Path = PUBLISHED_DIR) -> duckdb.DuckDBPyConnection:
    src = src or source(db_path, published_dir)
    if src == "warehouse":
        if not db_path.exists():
            raise FileNotFoundError(f"No warehouse at {db_path}. Run: python run_pipeline.py")
        return duckdb.connect(str(db_path), read_only=True)
    if src == "published":
        files = sorted(published_dir.glob("*__*.parquet"))
        if not files:
            raise FileNotFoundError(f"No published data in {published_dir}. Run: python -m pipeline.publish")
        con = duckdb.connect()            # in memory, nothing is written anywhere
        for schema in ALLOWED_SCHEMAS:
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        for f in files:
            schema, name = f.stem.split("__", 1)
            if schema in ALLOWED_SCHEMAS:
                con.execute(f"CREATE VIEW {schema}.{name} AS SELECT * FROM read_parquet('{f.as_posix()}')")
        return con
    raise FileNotFoundError("No data: run python run_pipeline.py (local) or python -m pipeline.publish")


def check_sql(sql: str) -> None:
    schemas = set(re.findall(r"\b(?:from|join)\s+([a-z_]+)\.", sql, flags=re.I))
    if not schemas or not schemas <= ALLOWED_SCHEMAS:
        raise ValueError(f"Only metric views may be read; this query reads {schemas or 'nothing'}")


def read(con: duckdb.DuckDBPyConnection, sql: str, params: tuple = ()) -> pd.DataFrame:
    check_sql(sql)
    return con.execute(sql, list(params)).df()


def manifest(published_dir: Path = PUBLISHED_DIR) -> dict:
    p = published_dir / "manifest.json"
    return json.loads(p.read_text()) if p.exists() else {}
