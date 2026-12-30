"""Totals of the real data. Build it first: python notebooks/00_download_and_clean.py"""

import pandas as pd
import pytest

from src.report import ROOT, build_block, replace_block


@pytest.fixture(scope="module")
def sales():
    path = ROOT / "data" / "clean_retail.csv"
    if not path.exists():
        pytest.fail("data/clean_retail.csv is missing. Run: python notebooks/00_download_and_clean.py")
    return pd.read_csv(path, dtype={"CustomerID": str, "InvoiceNo": str, "StockCode": str}, parse_dates=["InvoiceDate"])


def output(name):
    return pd.read_csv(ROOT / "outputs" / name)


def test_totals(sales):
    assert len(sales) == 388_276
    assert sales["InvoiceNo"].nunique() == 18_273
    assert sales["CustomerID"].nunique() == 4_324
    assert sales["Revenue"].sum() == pytest.approx(865_765_009.20, abs=0.01)


def test_the_large_cancelled_orders_are_gone(sales):
    assert not sales["InvoiceNo"].isin(["581483", "541431", "556444", "542303"]).any()
    assert output("top_products.csv")["product"].iloc[0] == "REGENCY CAKESTAND 3 TIER"


def test_only_products_with_a_price_and_a_customer_are_left(sales):
    assert sales["StockCode"].str.match(r"^\d{5}").all()
    assert (sales["Quantity"] > 0).all() and (sales["Revenue"] >= 0).all()
    assert sales[["CustomerID", "InvoiceDate", "Country"]].notna().all().all()


def test_every_saved_table_adds_up_to_the_same_total(sales):
    total = pytest.approx(sales["Revenue"].sum(), abs=1)
    bridge = output("cleaning_bridge.csv")
    assert bridge["value_inr"].iloc[-1] == total
    assert bridge["value_inr"].iloc[0] + bridge.loc[bridge["kind"] == "change", "value_inr"].sum() == total
    assert output("monthly_summary.csv")["total_revenue"].sum() == total
    assert output("rfm_segments.csv")["net_sales"].sum() == total
    cohorts = output("cohorts.csv")
    assert cohorts.loc[cohorts["months_later"] == 0, "active_customers"].sum() == sales["CustomerID"].nunique()


def test_readme_shows_the_current_results():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert replace_block(readme, build_block()) == readme, "Run: python -m src.report"
