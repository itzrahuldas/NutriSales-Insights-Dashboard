"""Run the numbered queries in sql/kpi_queries.sql."""

import re
import sqlite3
from pathlib import Path

import pandas as pd

SQL_PATH = Path(__file__).resolve().parent.parent / "sql" / "kpi_queries.sql"


def load_queries() -> dict[int, str]:
    parts = re.split(r"^-- QUERY (\d+):", SQL_PATH.read_text(encoding="utf-8"), flags=re.MULTILINE)
    return {int(number): "-- " + text.strip() for number, text in zip(parts[1::2], parts[2::2], strict=True)}


def run_query(number: int, connection: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query(load_queries()[number], connection)
