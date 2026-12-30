"""Turn the raw UCI Online Retail file into net product sales.

The raw file lists an order and its later cancellation as two separate rows. Dropping only the
cancellation leaves the cancelled order in the data, so cancelled units are taken off the sale
they belong to instead.
"""

from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

import pandas as pd

GBP_TO_INR = 105  # one fixed rate for every date, not a historical one
PRODUCT_CODE = r"^\d{5}"  # everything else is postage, a manual charge, a discount or a fee

# Cases checked by hand in the raw file, because no general rule finds them safely.
# Whole orders that a "Manual" line reversed for exactly the same amount. In the second one the shop
# had billed all 93 lines of order 540550 again and took them back 64 minutes later.
REVERSED_ORDERS = {"C556445": "556444", "C542348": "542303"}
# A credit note with a mistyped product code: 1,300 tea towels, sold on order 540818.
MISTYPED_CODES = {("C550456", "47566B"): "47556B"}


class Cleaned(NamedTuple):
    sales: pd.DataFrame  # one row per product line, after cancellations
    unmatched: pd.DataFrame  # cancellations that could not be matched to a sale
    bridge: pd.DataFrame  # how each rule changes the row count and the value


def load_raw(path: Path) -> pd.DataFrame:
    text = dict.fromkeys(["InvoiceNo", "StockCode", "Description", "CustomerID"], str)
    return pd.read_excel(path, engine="calamine", dtype=text)


def clean(raw: pd.DataFrame) -> Cleaned:
    raw = raw.reset_index(drop=True)
    bridge = [("Raw file", "total", len(raw), _value(raw))]

    def change(step: str, before: pd.DataFrame, after: pd.DataFrame) -> pd.DataFrame:
        bridge.append((step, "change", len(after) - len(before), _value(after) - _value(before)))
        return after

    known = change("Rows without a customer ID", raw, raw[raw["CustomerID"].notna()])
    unique = change("Exact duplicate rows", known, known.drop_duplicates())
    is_cancellation = unique["InvoiceNo"].str.startswith("C")
    orders = change("Cancellation rows, set aside", unique, unique[~is_cancellation])
    gross = change("Rows without a price", orders, orders[(orders["Quantity"] > 0) & (orders["UnitPrice"] > 0)])
    bridge.append(("Gross sales", "total", len(gross), _value(gross)))

    cancellations = unique[is_cancellation].copy()
    for (invoice, wrong_code), code in MISTYPED_CODES.items():
        mistyped = (cancellations["InvoiceNo"] == invoice) & (cancellations["StockCode"] == wrong_code)
        cancellations.loc[mistyped, "StockCode"] = code
    kept, unmatched = net_cancellations(gross, cancellations)
    net = change("Cancelled units, taken off their sale", gross, gross.assign(Quantity=kept)[kept > 0])
    products = change("Postage, manual charges and fees", net, net[net["StockCode"].str.match(PRODUCT_CODE)])
    bridge.append(("Net product sales", "total", len(products), _value(products)))

    unmatched = cancellations.assign(Quantity=unmatched)[unmatched > 0]
    unmatched["ValueGBP"] = (unmatched["Quantity"] * unmatched["UnitPrice"]).round(2)
    steps = pd.DataFrame(bridge, columns=["step", "kind", "rows", "value_gbp"])
    steps["value_inr"] = (steps["value_gbp"] * GBP_TO_INR).round(2) + 0.0  # no "-0"
    return Cleaned(_add_columns(products), unmatched, steps.drop(columns="value_gbp"))


def net_cancellations(sales: pd.DataFrame, cancellations: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Take cancelled units off the sales they belong to.

    A cancellation reduces earlier sales of the same product to the same customer, the newest first:
    in the first pass only sales at the same price, in the second at any price. The orders in
    REVERSED_ORDERS are removed as a whole.

    Returns the units left on every sale line and the units left on every cancellation.
    """
    left = sales["Quantity"].to_dict()
    open_units = (-cancellations["Quantity"]).to_dict()
    sale = sales[["InvoiceDate", "UnitPrice", "Quantity"]].to_dict("index")
    ordered = sales.sort_values("InvoiceDate", ascending=False, kind="stable")
    lines_of_product = defaultdict(list)
    for line, customer, code in zip(ordered.index, ordered["CustomerID"], ordered["StockCode"], strict=True):
        lines_of_product[customer, code].append(line)
    credits = list(cancellations.sort_values("InvoiceDate", kind="stable").itertuples())

    for same_price in (True, False):
        for credit in credits:
            for line in lines_of_product[credit.CustomerID, credit.StockCode]:
                if open_units[credit.Index] == 0:
                    break
                if sale[line]["InvoiceDate"] > credit.InvoiceDate:
                    continue
                if same_price and sale[line]["UnitPrice"] != credit.UnitPrice:
                    continue
                units = min(left[line], open_units[credit.Index])
                left[line] -= units
                open_units[credit.Index] -= units

    for credit_invoice, sale_invoice in REVERSED_ORDERS.items():
        credited = cancellations[cancellations["InvoiceNo"] == credit_invoice]
        sold = sales[sales["InvoiceNo"] == sale_invoice]
        if round(_value(credited) + _value(sold), 2) != 0:
            raise ValueError(f"{credit_invoice} does not have the value of order {sale_invoice}")
        left.update(dict.fromkeys(sold.index, 0))
        open_units.update(dict.fromkeys(credited.index, 0))

    return pd.Series(left, dtype="int64"), pd.Series(open_units, dtype="int64")


def _value(rows: pd.DataFrame) -> float:
    return (rows["Quantity"] * rows["UnitPrice"]).sum()


def _add_columns(sales: pd.DataFrame) -> pd.DataFrame:
    sales = sales.copy()
    names = sales["Description"].str.strip().str.upper()
    sales["Description"] = names.groupby(sales["StockCode"]).transform(lambda name: name.mode().iloc[0])
    sales["Country"] = sales["Country"].replace({"EIRE": "Ireland"})
    sales["UnitPrice"] = (sales["UnitPrice"] * GBP_TO_INR).round(4)
    sales["Revenue"] = (sales["Quantity"] * sales["UnitPrice"]).round(2)
    sales["Month"] = sales["InvoiceDate"].dt.strftime("%Y-%m")
    sales["Year"] = sales["InvoiceDate"].dt.year
    sales["Hour"] = sales["InvoiceDate"].dt.hour
    sales["DayOfWeek"] = sales["InvoiceDate"].dt.day_name()
    return sales.reset_index(drop=True)
