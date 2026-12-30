"""Repeat rate, segments and the SQL queries on a few hand-made orders."""

import sqlite3

import pandas as pd
import pytest

from src.customers import repeat_rate, returned_within, rfm, segment_summary
from src.queries import load_queries, run_query


def orders(*rows):
    """Rows of (customer, date) or (customer, date, revenue)."""
    data = pd.DataFrame([(row + (100.0,))[:3] for row in rows], columns=["CustomerID", "InvoiceDate", "Revenue"])
    data["InvoiceDate"] = pd.to_datetime(data["InvoiceDate"], format="ISO8601")
    data["InvoiceNo"] = [str(number) for number in range(len(data))]
    return data.assign(StockCode="10001", Description="MUG", Quantity=1, UnitPrice=100.0, Country="United Kingdom")


def test_two_invoices_on_one_day_are_not_a_repeat_order():
    sales = orders(("A", "2011-01-05 09:00"), ("A", "2011-01-05 15:00"), ("B", "2011-01-05"), ("B", "2011-01-06"))
    assert repeat_rate(sales) == 0.5


def test_returned_within_counts_only_customers_who_had_enough_time():
    sales = orders(
        ("before the period", "2010-12-31"),
        ("before the period", "2011-01-10"),
        ("came back on day 90", "2011-01-01"),
        ("came back on day 90", "2011-04-01"),
        ("came back on day 91", "2011-01-01"),
        ("came back on day 91", "2011-04-02"),
        ("never came back", "2011-01-01"),
        ("too late to judge", "2011-01-03"),
        ("too late to judge", "2011-01-04"),
    )
    assert returned_within(sales, 90, "2011-01-01") == (pytest.approx(1 / 3), 3)


def test_customers_with_equal_values_get_equal_scores():
    one_time = [(f"one {n}", "2011-01-05") for n in range(7)]
    sales = orders(*one_time, ("two", "2011-01-05"), ("two", "2011-02-05"), ("three", "2011-01-05"))
    table = rfm(sales)
    assert table.loc[[name for name, _ in one_time], ["R", "F", "M", "segment"]].drop_duplicates().shape[0] == 1
    assert table[["R", "F", "M"]].stack().between(1, 5).all()
    assert table.loc["two", "F"] == 5


def test_segments_cover_every_customer_once():
    rows = [(f"C{n}", f"2011-{1 + n % 12:02d}-{1 + day:02d}", 10.0 * (n + 1)) for n in range(60) for day in range(1 + n % 5)]
    sales = orders(*rows)
    table = rfm(sales)
    summary = segment_summary(table).dropna()
    assert summary["customers"].sum() == sales["CustomerID"].nunique()
    assert summary["net_sales"].sum() == pytest.approx(sales["Revenue"].sum())
    quiet = table[table["R"] <= 2]
    assert set(quiet["segment"]) <= {"At risk", "Lapsed"} and len(quiet)
    assert (table.loc[table["segment"] == "New", "order_days"] == 1).all()


@pytest.fixture
def database():
    sales = orders(
        ("A", "2010-12-05"),
        ("A", "2011-01-20"),
        ("A", "2011-01-21"),
        ("B", "2010-12-31"),
        ("B", "2011-02-01"),
        ("C", "2011-01-01"),
        ("C", "2011-02-09"),
    )
    connection = sqlite3.connect(":memory:")
    sales.to_sql("sales", connection, index=False)
    yield connection
    connection.close()


def test_the_last_month_is_marked_and_gets_no_growth(database):
    monthly = run_query(1, database).set_index("month")
    assert monthly["total_revenue"].to_dict() == {"2010-12": 200, "2011-01": 300, "2011-02": 200}
    assert monthly["is_part_month"].to_dict() == {"2010-12": 0, "2011-01": 0, "2011-02": 1}
    assert monthly.loc["2011-01", "mom_growth_pct"] == 50
    assert pd.isna(monthly.loc["2011-02", "mom_growth_pct"])


def test_unusual_months_are_measured_on_full_months_only(database):
    """200 and 300 have a mean of 250 and a standard deviation of 50."""
    assert run_query(7, database)[["month", "z_score"]].to_numpy().tolist() == [["2010-12", -1], ["2011-01", 1]]


def test_the_average_price_is_per_unit_not_per_line():
    connection = sqlite3.connect(":memory:")
    sales = orders(("A", "2011-01-05", 200.0), ("B", "2011-01-06", 90.0)).assign(Quantity=[1, 9], UnitPrice=[200.0, 10.0])
    sales.to_sql("sales", connection, index=False)
    assert run_query(4, connection)["avg_unit_price"].tolist() == [29.0]


def test_cohorts_count_each_customer_once_per_month_across_the_new_year(database):
    cohorts = run_query(3, database)
    columns = ["cohort_month", "months_later", "active_customers", "active_pct"]
    assert cohorts[columns].to_numpy().tolist() == [
        ["2010-12", 0, 2, 100],
        ["2010-12", 1, 1, 50],
        ["2010-12", 2, 1, 50],
        ["2011-01", 0, 1, 100],
        ["2011-01", 1, 1, 100],
    ]


@pytest.mark.parametrize("number", range(1, 8))
def test_every_query_runs(database, number):
    assert len(load_queries()) == 7
    assert len(run_query(number, database)) > 0
