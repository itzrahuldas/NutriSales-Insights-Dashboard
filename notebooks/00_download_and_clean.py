"""Build data/clean_retail.csv and data/retail.db from the UCI Online Retail file.

Run this first: python notebooks/00_download_and_clean.py
The cleaning rules are in src/cleaning.py.
"""

import io
import sqlite3
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.cleaning import GBP_TO_INR, clean, load_raw  # noqa: E402

UCI_URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
RAW_PATH = ROOT / "data" / "Online Retail.xlsx"
CLEAN_PATH = ROOT / "data" / "clean_retail.csv"
DB_PATH = ROOT / "data" / "retail.db"
BRIDGE_PATH = ROOT / "outputs" / "cleaning_bridge.csv"
UNMATCHED_PATH = ROOT / "data" / "unmatched_cancellations.csv"


def download_raw() -> None:
    print(f"Downloading {UCI_URL}")
    with urllib.request.urlopen(UCI_URL, timeout=120) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    RAW_PATH.write_bytes(archive.read("Online Retail.xlsx"))


def main() -> None:
    if not RAW_PATH.exists():
        download_raw()
    sales, unmatched, bridge = clean(load_raw(RAW_PATH))

    sales.to_csv(CLEAN_PATH, index=False, lineterminator="\n")
    bridge.to_csv(BRIDGE_PATH, index=False, lineterminator="\n")
    unmatched.to_csv(UNMATCHED_PATH, index=False, lineterminator="\n")
    connection = sqlite3.connect(DB_PATH)
    sales.to_sql("sales", connection, if_exists="replace", index=False)
    connection.close()

    formats = {"rows": "{:,}".format, "value_inr": "{:,.0f}".format}
    print(bridge.drop(columns="kind").to_string(index=False, formatters=formats))
    missed = unmatched["ValueGBP"].sum() * GBP_TO_INR
    print(f"\nCancellations that could not be matched, not deducted: {len(unmatched):,} rows, INR {missed:,.0f}")
    print("Saved data/clean_retail.csv and data/retail.db")


if __name__ == "__main__":
    main()
