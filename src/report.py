"""Write the results block of the README from the built data: python -m src.report"""

import re
import sqlite3
from pathlib import Path

import pandas as pd

from src.cleaning import GBP_TO_INR, PRODUCT_CODE
from src.customers import repeat_rate, returned_within, rfm, segment_summary
from src.queries import run_query

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
START, END = "<!-- results:start -->", "<!-- results:end -->"


def million(value: float) -> str:
    return f"₹{value / 1e6:.1f} million"


def month_name(month: str) -> str:
    return pd.Period(month).strftime("%B %Y")


def build_block() -> str:
    sales = pd.read_csv(
        ROOT / "data" / "clean_retail.csv",
        dtype={"CustomerID": str, "InvoiceNo": str, "StockCode": str},
        parse_dates=["InvoiceDate"],
    )
    unmatched = pd.read_csv(ROOT / "data" / "unmatched_cancellations.csv")
    bridge = pd.read_csv(ROOT / "outputs" / "cleaning_bridge.csv").set_index("step")
    connection = sqlite3.connect(ROOT / "data" / "retail.db")
    monthly, orders, top, countries = (run_query(number, connection) for number in (1, 2, 4, 5))
    connection.close()

    total = orders.iloc[0]
    fastest = monthly.loc[monthly["mom_growth_pct"].idxmax()]
    best = monthly.loc[monthly["total_revenue"].idxmax()]
    last_day = sales["InvoiceDate"].max()
    home, second, third = (countries.iloc[place] for place in range(3))
    came_back, new_customers = returned_within(sales, 90, "2011-01-01")
    order_values = sales.groupby("InvoiceNo")["Revenue"].sum()
    abroad = sales[sales["Country"] == second["Country"]].groupby("CustomerID")["Revenue"].sum()
    customers = rfm(sales)
    quiet_from = customers.loc[customers["segment"] == "At risk", "recency_days"].min()
    segments = segment_summary(customers).set_index("segment")
    champions, at_risk = segments.loc["Champions"], segments.loc["At risk"]
    missed = unmatched["ValueGBP"].sum() * GBP_TO_INR
    is_product = unmatched["StockCode"].astype(str).str.match(PRODUCT_CODE)
    missed_products = unmatched.loc[is_product, "ValueGBP"].sum() * GBP_TO_INR
    no_id = bridge.loc["Rows without a customer ID"]
    no_id_share = -no_id["value_inr"] / bridge.loc["Raw file", "value_inr"]

    lines = [
        f"- **Sales:** {million(total['total_revenue'])} in {total['total_orders']:,.0f} orders from "
        f"{sales['CustomerID'].nunique():,} customers. The average order is ₹{total['avg_order_value']:,.0f}, "
        f"the median order ₹{order_values.median():,.0f}.",
        f"- **Months:** {month_name(best['month'])} sold most ({million(best['total_revenue'])}). "
        f"{month_name(fastest['month'])} grew fastest (+{fastest['mom_growth_pct']:.1f}% on the month before). "
        f"{month_name(monthly.iloc[-1]['month'])} is a part month: the data stops on day {last_day.day}.",
        f"- **Top product:** {top.iloc[0]['product'].capitalize()}, {million(top.iloc[0]['total_revenue'])}.",
        f"- **Countries:** {home['revenue_share_pct']:.1f}% of sales come from the {home['Country']}. "
        f"{second['Country']} ({million(second['total_revenue'])}) and {third['Country']} "
        f"({million(third['total_revenue'])}) follow, but with only {second['unique_customers']} and "
        f"{third['unique_customers']} customers. One of them makes {abroad.max() / abroad.sum():.0%} of the sales in the "
        f"{second['Country']}.",
        f"- **Repeat customers:** {repeat_rate(sales):.1%} ordered on at least two days. That favours customers who "
        f"joined early. Of {new_customers:,} new customers in 2011 with 90 days of data after their first order, "
        f"{came_back:.1%} came back within those 90 days.",
        f"- **Segments:** Champions are {champions['customer_share_pct']:.1f}% of customers and bring "
        f"{champions['sales_share_pct']:.1f}% of sales. {at_risk['customers']:,.0f} customers worth "
        f"{million(at_risk['net_sales'])} are at risk: they ordered on two or more days, but not in the last "
        f"{quiet_from - 1} days.",
        "",
        "How the raw file becomes these sales:",
        "",
        "| Step | Rows | Value |",
        "|---|---:|---:|",
    ]
    for step, row in bridge.iterrows():
        if row["kind"] == "total":
            lines.append(f"| **{step}** | **{row['rows']:,}** | **₹{row['value_inr'] / 1e6:,.1f} million** |")
        else:
            lines.append(f"| {step} | {row['rows']:+,} | {row['value_inr'] / 1e6:+,.1f} million |")
    lines += [
        "",
        "Cancelled units are deducted at the price of their sale and in the month of their sale, not of the return.",
        "",
        "What these sales leave out:",
        "",
        f"- {-no_id['rows']:,} rows have no customer ID. They hold {no_id_share:.1%} of the value in the raw file.",
        f"- {len(unmatched):,} cancellation rows worth {million(missed)} could not be matched to a sale, so they are "
        f"not deducted. Net sales could be up to {missed / total['total_revenue']:.1%} too high. Product returns make up "
        f"{million(missed_products)} of these rows. The rest are manual credits, postage, discounts and fees.",
    ]
    return "\n".join(lines)


def replace_block(readme: str, block: str) -> str:
    pattern = re.compile(f"{re.escape(START)}.*?{re.escape(END)}", re.DOTALL)
    updated, count = pattern.subn(lambda _: f"{START}\n{block}\n{END}", readme)
    if count != 1:
        raise ValueError(f"README.md needs exactly one {START} ... {END} block, found {count}")
    return updated


if __name__ == "__main__":
    README.write_text(replace_block(README.read_text(encoding="utf-8"), build_block()), encoding="utf-8", newline="\n")
    print("Updated the results in README.md")
