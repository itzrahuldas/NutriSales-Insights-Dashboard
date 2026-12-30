"""Each cleaning rule on a few rows that show the problem it solves."""

import pandas as pd
import pytest

from src.cleaning import GBP_TO_INR, clean

COLUMNS = ["InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "CustomerID", "Country"]


def frame(*rows):
    data = pd.DataFrame([(*row, "United Kingdom") for row in rows], columns=COLUMNS)
    return data.assign(InvoiceDate=pd.to_datetime(data["InvoiceDate"]))


def cleaned(*rows):
    return clean(frame(*rows))


def units(result):
    return dict(zip(result.sales["InvoiceNo"], result.sales["Quantity"], strict=True))


MUG = ("1", "10001", "Mug", 10, "2011-03-01 09:00", 2.0, "A")


def test_a_cancelled_order_disappears():
    """The real case: 80,995 paper birds, cancelled 12 minutes after the order."""
    result = cleaned(
        MUG,
        ("2", "23843", "PAPER CRAFT", 80995, "2011-12-09 09:15", 2.08, "B"),
        ("C3", "23843", "PAPER CRAFT", -80995, "2011-12-09 09:27", 2.08, "B"),
    )
    assert units(result) == {"1": 10}
    assert result.sales["Revenue"].sum() == 10 * 2.0 * GBP_TO_INR


def test_a_partly_cancelled_line_keeps_the_rest():
    result = cleaned(MUG, ("C2", "10001", "Mug", -4, "2011-03-05 09:00", 2.0, "A"))
    assert units(result) == {"1": 6}
    assert result.sales["Revenue"].tolist() == [6 * 2.0 * GBP_TO_INR]


def test_a_sale_at_the_same_price_is_reduced_first():
    result = cleaned(
        MUG,
        ("2", "10001", "Mug", 10, "2011-03-02 09:00", 1.5, "A"),
        ("C3", "10001", "Mug", -12, "2011-03-04 09:00", 2.0, "A"),
    )
    assert units(result) == {"2": 8}


def test_the_newest_of_two_sales_is_reduced_first():
    result = cleaned(
        MUG,
        ("2", "10001", "Mug", 10, "2011-03-02 09:00", 2.0, "A"),
        ("C3", "10001", "Mug", -5, "2011-03-04 09:00", 2.0, "A"),
    )
    assert units(result) == {"1": 10, "2": 5}


@pytest.mark.parametrize(
    "cancellation",
    [
        ("C9", "10001", "Mug", -10, "2011-02-01 09:00", 2.0, "A"),
        ("C9", "10001", "Mug", -10, "2011-03-05 09:00", 2.0, "OTHER"),
        ("C9", "10002", "Cup", -10, "2011-03-05 09:00", 2.0, "A"),
    ],
    ids=["before the sale", "other customer", "other product"],
)
def test_a_cancellation_without_a_matching_sale_is_reported_not_deducted(cancellation):
    result = cleaned(MUG, cancellation)
    assert units(result) == {"1": 10}
    assert result.unmatched["Quantity"].tolist() == [10]
    assert result.unmatched["ValueGBP"].tolist() == [20.0]


def test_a_checked_credit_removes_the_whole_order():
    """60 picnic baskets for 38,970 pounds, reversed 3 minutes later as "Manual" without the product code."""
    basket = ("556444", "22502", "PICNIC BASKET", 60, "2011-06-10 15:28", 649.5, "A")
    result = cleaned(MUG, basket, ("C556445", "M", "Manual", -1, "2011-06-10 15:31", 38970.0, "A"))
    assert units(result) == {"1": 10}
    assert result.unmatched.empty


def test_a_checked_credit_must_have_the_value_of_the_order():
    basket = ("556444", "22502", "PICNIC BASKET", 60, "2011-06-10 15:28", 649.5, "A")
    with pytest.raises(ValueError, match="C556445"):
        cleaned(basket, ("C556445", "M", "Manual", -1, "2011-06-10 15:31", 38969.0, "A"))


def test_any_other_manual_credit_is_reported_not_deducted():
    """An equal amount alone proves nothing: in the raw file it also happens by chance."""
    result = cleaned(MUG, ("C2", "M", "Manual", -1, "2011-03-01 09:05", 20.0, "A"))
    assert units(result) == {"1": 10}
    assert len(result.unmatched) == 1


def test_a_credit_with_a_mistyped_code_finds_its_sale():
    result = cleaned(
        MUG,
        ("540818", "47556B", "TEA TOWELS", 1300, "2011-01-11 12:57", 2.55, "A"),
        ("C550456", "47566B", "PARTY BUNTING", -1300, "2011-04-18 13:08", 2.55, "A"),
    )
    assert units(result) == {"1": 10}


def test_exact_duplicates_count_once():
    assert cleaned(MUG, MUG).sales["Quantity"].tolist() == [10]
    assert len(cleaned(MUG, (*MUG[:3], 11, *MUG[4:])).sales) == 2


@pytest.mark.parametrize("code", ["POST", "M", "D", "C2", "DOT", "BANK CHARGES", "CRUK"])
def test_postage_and_other_charges_are_not_products(code):
    assert units(cleaned(MUG, ("2", code, "Charge", 1, "2011-03-01 09:00", 50.0, "A"))) == {"1": 10}


def test_rows_without_a_customer_or_a_price_are_left_out():
    no_customer = ("2", "10001", "Mug", 5, "2011-03-01 09:00", 2.0, None)
    free = ("3", "10001", "Mug", 5, "2011-03-01 09:00", 0.0, "A")
    assert units(cleaned(MUG, no_customer, free)) == {"1": 10}


def test_a_product_has_one_name():
    """213 products appear under several names, which would split them in the ranking."""
    names = [" White Heart ", "WHITE HEART", "CREAM HEART"]
    rows = [(str(i), "85123A", name, 1, "2011-03-01 09:00", 2.0, "A") for i, name in enumerate(names)]
    assert set(cleaned(*rows).sales["Description"]) == {"WHITE HEART"}


def test_the_bridge_adds_up():
    result = cleaned(
        MUG,
        MUG,
        ("2", "POST", "Postage", 1, "2011-03-01 09:00", 5.0, "A"),
        ("3", "10001", "Mug", 5, "2011-03-01 09:00", 2.0, None),
        ("C4", "10001", "Mug", -4, "2011-03-05 09:00", 2.0, "A"),
        ("C5", "10009", "Old", -1, "2011-03-05 09:00", 9.0, "A"),
    )
    steps = result.bridge.set_index("step")
    changes = steps[steps["kind"] == "change"]
    assert steps.loc["Raw file", "rows"] + changes["rows"].sum() == steps.loc["Net product sales", "rows"] == 1
    total = steps.loc["Raw file", "value_inr"] + changes["value_inr"].sum()
    assert total == pytest.approx(steps.loc["Net product sales", "value_inr"]) == result.sales["Revenue"].sum()
