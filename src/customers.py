"""Repeat rate and RFM segments, built from the net sales table."""

import pandas as pd

SEGMENTS = ["Champions", "Regulars", "At risk", "New", "Occasional", "Lapsed"]


def order_days(sales: pd.DataFrame) -> pd.DataFrame:
    """One row per customer and day with an order. Two invoices on one day count as one purchase."""
    days = pd.DataFrame({"CustomerID": sales["CustomerID"], "Day": sales["InvoiceDate"].dt.normalize()})
    return days.drop_duplicates().sort_values(["CustomerID", "Day"], ignore_index=True)


def repeat_rate(sales: pd.DataFrame) -> float:
    """Share of customers who ordered on at least two days."""
    return (order_days(sales).groupby("CustomerID").size() >= 2).mean()


def returned_within(sales: pd.DataFrame, days: int, first_order_from: str) -> tuple[float, int]:
    """Share of new customers who ordered again within a number of days, and how many customers count.

    Only customers with that many days of data after their first order count. Without this limit,
    customers who joined last week would look as if they never came back.
    """
    orders = order_days(sales)
    first = orders.groupby("CustomerID")["Day"].min()
    second = orders[orders.duplicated("CustomerID")].groupby("CustomerID")["Day"].min()
    window = pd.Timedelta(days=days)
    counted = first[(first >= first_order_from) & (first + window <= orders["Day"].max())]
    gap = second.reindex(counted.index) - counted
    return (gap <= window).mean(), len(counted)


def rfm(sales: pd.DataFrame) -> pd.DataFrame:
    """Recency, frequency and value per customer, with scores from 1 (low) to 5 (high) and a segment.

    Customers with the same value get the same score, so one-time buyers are never split.
    """
    orders = order_days(sales)
    grouped = orders.groupby("CustomerID")["Day"]
    table = pd.DataFrame(
        {
            "recency_days": (orders["Day"].max() - grouped.max()).dt.days,
            "order_days": grouped.size(),
            "net_sales": sales.groupby("CustomerID")["Revenue"].sum().round(2),
        }
    )
    table["R"] = _score(-table["recency_days"])
    table["F"] = _score(table["order_days"])
    table["M"] = _score(table["net_sales"])
    table["segment"] = [_segment(*row) for row in zip(table["R"], table["F"], table["order_days"], strict=True)]
    return table


def _score(values: pd.Series) -> pd.Series:
    return (values.rank(pct=True) * 5).apply(lambda rank: min(5, int(rank) + 1))


def _segment(recency: int, frequency: int, days: int) -> str:
    if recency <= 2:
        return "At risk" if frequency >= 3 else "Lapsed"
    if frequency >= 4 and recency >= 4:
        return "Champions"
    if frequency >= 3:
        return "Regulars"
    return "New" if days == 1 and recency >= 4 else "Occasional"


def segment_summary(table: pd.DataFrame) -> pd.DataFrame:
    summary = table.groupby("segment").agg(
        customers=("net_sales", "size"),
        median_recency_days=("recency_days", "median"),
        median_order_days=("order_days", "median"),
        median_net_sales=("net_sales", "median"),
        net_sales=("net_sales", "sum"),
    )
    summary.insert(1, "customer_share_pct", (summary["customers"] / summary["customers"].sum() * 100).round(1))
    summary["sales_share_pct"] = (summary["net_sales"] / summary["net_sales"].sum() * 100).round(1)
    return summary.reindex(SEGMENTS).round(2).reset_index()
