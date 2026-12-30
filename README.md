# NutriSales Insights Dashboard

[![CI](https://github.com/itzrahuldas/NutriSales-Insights-Dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/itzrahuldas/NutriSales-Insights-Dashboard/actions/workflows/ci.yml)

Sales and customer analysis of a UK online gift shop with Python, SQL and Power BI.

**The data is real:** [Online Retail](https://doi.org/10.24432/C5BW33) from the UCI Machine Learning Repository (Daqing Chen, 2015, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). It holds the orders of a UK shop that sells gifts, from 1 December 2010 to 9 December 2011. Many of its customers are wholesalers. "NutriSales" is only the project's name: the shop doesn't sell food.

**Currency:** the file is in pounds. All amounts here are converted at a fixed ₹105 per pound. That isn't the rate of 2011.

## Results

All numbers are net product sales to customers with an ID. `python -m src.report` writes this section from the data.

<!-- results:start -->
- **Sales:** ₹865.8 million in 18,273 orders from 4,324 customers. The average order is ₹47,379, the median order ₹31,240.
- **Months:** November 2011 sold most (₹117.6 million). September 2011 grew fastest (+50.8% on the month before). December 2011 is a part month: the data stops on day 9.
- **Top product:** Regency cakestand 3 tier, ₹14.0 million.
- **Countries:** 82.2% of sales come from the United Kingdom. Netherlands (₹29.8 million) and Ireland (₹25.9 million) follow, but with only 9 and 3 customers. One of them makes 98% of the sales in the Netherlands.
- **Repeat customers:** 64.0% ordered on at least two days. That favours customers who joined early. Of 2,481 new customers in 2011 with 90 days of data after their first order, 40.5% came back within those 90 days.
- **Segments:** Champions are 27.5% of customers and bring 69.4% of sales. 725 customers worth ₹81.6 million are at risk: they ordered on two or more days, but not in the last 71 days.

How the raw file becomes these sales:

| Step | Rows | Value |
|---|---:|---:|
| **Raw file** | **541,909** | **₹1,023.5 million** |
| Rows without a customer ID | -135,080 | -152.0 million |
| Exact duplicate rows | -5,225 | -2.3 million |
| Cancellation rows, set aside | -8,872 | +63.9 million |
| Rows without a price | -40 | +0.0 million |
| **Gross sales** | **392,692** | **₹933.2 million** |
| Cancelled units, taken off their sale | -2,928 | -54.5 million |
| Postage, manual charges and fees | -1,488 | -12.8 million |
| **Net product sales** | **388,276** | **₹865.8 million** |

Cancelled units are deducted at the price of their sale and in the month of their sale, not of the return.

What these sales leave out:

- 135,080 rows have no customer ID. They hold 14.9% of the value in the raw file.
- 1,389 cancellation rows worth ₹9.8 million could not be matched to a sale, so they are not deducted. Net sales could be up to 1.1% too high. Product returns make up ₹2.2 million of these rows. The rest are manual credits, postage, discounts and fees.
<!-- results:end -->

![Net product sales per month](outputs/monthly_revenue.png)

![Top 10 products](outputs/top_products.png)

![Customer segments](outputs/rfm_segments.png)

![Monthly cohorts](outputs/cohorts.png)

More charts: [countries](outputs/country_revenue.png), [day and hour](outputs/heatmap.png).

## Why cancellations need care

A cancelled order appears twice in the raw file: the order, and a later row with a negative quantity. If you drop only the negative rows, the cancelled order still counts as a sale. The two biggest cases:

| Order | Cancelled by | What happened |
|---|---|---|
| 581483 | C581484 | 80,995 paper birds for £168,469.60, cancelled 12 minutes later |
| 541431 | C541433 | 74,215 storage jars for £77,183.60, cancelled 16 minutes later |

So `src/cleaning.py` takes cancelled units off the sale they belong to. It looks for earlier orders of the same customer and product, first at the same price, then at any price, and starts with the newest.

Three cases can't be found by a rule. They are listed by hand in `src/cleaning.py`:

- Order 556444, 60 picnic baskets for £38,970, was reversed three minutes later by a line called "Manual" without the product code.
- Order 542303 billed all 93 lines of an earlier order again. A "Manual" line took it back 64 minutes later.
- A credit for 1,300 tea towels (£3,315) has a mistyped product code.

Matching every "Manual" credit by its amount would be wrong: in this file, equal amounts also happen by chance.

## Run it

You need Python 3.11.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python notebooks/00_download_and_clean.py
jupyter nbconvert --to notebook --execute --inplace notebooks/01_eda.ipynb notebooks/02_customers.ipynb
python -m src.report
pytest
```

On macOS or Linux, activate with `source .venv/bin/activate`.

The first script reads `data/Online Retail.xlsx`, or downloads it from UCI if it's missing. It writes `data/clean_retail.csv` and `data/retail.db`.

## What is in the repo

- `src/cleaning.py`: the cleaning rules
- `src/customers.py`: repeat rate and RFM segments
- `sql/kpi_queries.sql`: seven queries for growth, average order value, cohorts, products, countries, active customers and unusual months. The notebooks run them from this file
- `notebooks/01_eda.ipynb`: sales by month, product, country and hour
- `notebooks/02_customers.ipynb`: repeat rate, cohorts and segments
- `outputs/`: the charts and result tables
- `tests/`: tests for the cleaning rules, the customer rules, the SQL and the totals. CI rebuilds everything from the raw file and fails if a saved table or a number in the results section differs
- `dashboard/NutriSales_Dashboard.pbix`: a one-page Power BI report. **It still shows the numbers from before the cancellation fix** and will be rebuilt on the new data

## Limits

- The file covers one year, so it can't show whether the autumn peak returns every year.
- Customers who first appear in December 2010 may have ordered before. That cohort is not a group of new customers.
- For the many wholesalers among the customers, ordering again is routine, so the repeat rate is not proof of loyalty.
- Exact duplicate rows are dropped as input errors. Some of them may be real second purchases of the same item.
- Returns made after 9 December 2011 are not in the file, so the last weeks look slightly better than they were.
- Amounts are sales, not profit. The file has no costs.
