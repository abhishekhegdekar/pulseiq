"""Shared settings. Every script imports paths from here, so nothing depends on the folder you run from."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]           # the repository folder
CSV_DIR = ROOT / "03_Data" / "csv"                   # the raw exports
DB_PATH = Path(os.environ.get("PULSEIQ_DB", ROOT / "pulseiq.duckdb"))   # one-file database
SQL_DIR = ROOT / "sql"

# Tables that are reference / governance sheets, not data feeds. They are loaded to raw but have no contract.
REFERENCE_TABLES = {"data_dictionary", "metric_dictionary", "data_contracts", "dq_checks_catalog"}


def sql_str(value) -> str:
    """Turn a Python value into a safe SQL text literal: O'Brien -> 'O''Brien'."""
    return "'" + str(value).replace("'", "''") + "'"


def ident(name: str) -> str:
    """Quote a column or table name for SQL."""
    return '"' + name.replace('"', '""') + '"'
