-- =============================================================
-- NutriSales Insights Dashboard — KPI Queries
-- Database: SQLite (data/retail.db), built by notebooks/00_download_and_clean.py
-- Table "sales": one row per product line, net of cancellations
-- The notebooks run these queries from this file, see src/queries.py
-- =============================================================


-- ---------------------------------------------------------------
-- QUERY 1: Monthly Revenue + Month-over-Month (MoM) Growth %
-- WHY: Shows revenue trend and identifies high-growth months.
--      LAG() window function compares current row to previous row
--      ordered by month. The data stops on 9 December 2011, so the
--      last month is marked and gets no growth figure.
-- ---------------------------------------------------------------
WITH monthly AS (
    SELECT
        strftime('%Y-%m', InvoiceDate) AS month,
        ROUND(SUM(Revenue), 2)         AS total_revenue,
        COUNT(DISTINCT InvoiceNo)      AS total_orders,
        COUNT(DISTINCT CustomerID)     AS unique_customers,
        MAX(date(InvoiceDate)) = (SELECT MAX(date(InvoiceDate)) FROM sales) AS is_part_month
    FROM sales
    GROUP BY month
),
growth AS (
    SELECT
        *,
        LAG(total_revenue) OVER (ORDER BY month) AS prev_revenue
    FROM monthly
)
SELECT
    month,
    total_revenue,
    total_orders,
    unique_customers,
    CASE WHEN is_part_month = 0 THEN
        ROUND((total_revenue - prev_revenue) * 100.0 / prev_revenue, 2)
    END AS mom_growth_pct,
    is_part_month
FROM growth
ORDER BY month;


-- ---------------------------------------------------------------
-- QUERY 2: Average Order Value (AOV)
-- WHY: AOV = Revenue / Orders. Higher AOV = customers spending
--      more per transaction. Key eCommerce health metric.
--      COUNT(DISTINCT InvoiceNo) counts orders, not order lines.
-- ---------------------------------------------------------------
SELECT
    COUNT(DISTINCT InvoiceNo)                          AS total_orders,
    ROUND(SUM(Revenue), 2)                             AS total_revenue,
    ROUND(SUM(Revenue) / COUNT(DISTINCT InvoiceNo), 2) AS avg_order_value
FROM sales;


-- ---------------------------------------------------------------
-- QUERY 3: Monthly Cohorts
-- WHY: Groups customers by the month of their first order and shows
--      which share ordered again 1, 2, 3 ... months later.
--      The first cohort (2010-12) also holds older customers, because
--      the data has no orders from before December 2010.
-- ---------------------------------------------------------------
WITH first_order AS (
    SELECT
        CustomerID,
        MIN(InvoiceDate) AS first_date
    FROM sales
    GROUP BY CustomerID
),
active AS (
    SELECT DISTINCT
        s.CustomerID,
        strftime('%Y-%m', f.first_date) AS cohort_month,
        (strftime('%Y', s.InvoiceDate) - strftime('%Y', f.first_date)) * 12
            + strftime('%m', s.InvoiceDate) - strftime('%m', f.first_date) AS months_later
    FROM sales s
    JOIN first_order f ON s.CustomerID = f.CustomerID
),
counts AS (
    SELECT
        cohort_month,
        months_later,
        COUNT(*) AS active_customers
    FROM active
    GROUP BY cohort_month, months_later
)
SELECT
    cohort_month,
    months_later,
    FIRST_VALUE(active_customers) OVER cohort AS cohort_size,
    active_customers,
    ROUND(active_customers * 100.0 / FIRST_VALUE(active_customers) OVER cohort, 1) AS active_pct
FROM counts
WINDOW cohort AS (PARTITION BY cohort_month ORDER BY months_later)
ORDER BY cohort_month, months_later;


-- ---------------------------------------------------------------
-- QUERY 4: Top 10 Products by Revenue
-- WHY: Shows which products bring in the most money. The table holds
--      no cancelled units, postage or manual charges, which used to
--      take four of the ten places.
-- ---------------------------------------------------------------
SELECT
    StockCode                      AS stock_code,
    Description                    AS product,
    SUM(Quantity)                  AS units_sold,
    ROUND(SUM(Revenue), 2)         AS total_revenue,
    COUNT(DISTINCT InvoiceNo)      AS order_count,
    ROUND(SUM(Revenue) / SUM(Quantity), 2) AS avg_unit_price
FROM sales
GROUP BY StockCode, Description
ORDER BY total_revenue DESC
LIMIT 10;


-- ---------------------------------------------------------------
-- QUERY 5: Revenue by Country (Top 10)
-- WHY: Identifies geographic concentration risk. If 95%+ of
--      revenue is from one country, that's a business risk.
-- ---------------------------------------------------------------
SELECT
    Country,
    COUNT(DISTINCT CustomerID)     AS unique_customers,
    COUNT(DISTINCT InvoiceNo)      AS total_orders,
    ROUND(SUM(Revenue), 2)         AS total_revenue,
    ROUND(
        SUM(Revenue) * 100.0 /
        (SELECT SUM(Revenue) FROM sales), 2
    )                              AS revenue_share_pct
FROM sales
GROUP BY Country
ORDER BY total_revenue DESC
LIMIT 10;


-- ---------------------------------------------------------------
-- QUERY 6: Monthly Unique Customers
-- WHY: Shows whether a strong month comes from more active customers
--      or from more spend per customer. It does not separate new
--      customers from old ones; the cohorts in query 3 do.
-- ---------------------------------------------------------------
SELECT
    strftime('%Y-%m', InvoiceDate) AS month,
    COUNT(DISTINCT CustomerID)     AS unique_customers,
    COUNT(DISTINCT InvoiceNo)      AS total_orders,
    ROUND(SUM(Revenue), 2)         AS total_revenue,
    ROUND(
        SUM(Revenue) / COUNT(DISTINCT CustomerID), 2
    )                              AS revenue_per_customer
FROM sales
GROUP BY month
ORDER BY month;


-- ---------------------------------------------------------------
-- QUERY 7: Outlier Detection — Monthly Revenue Z-Score
-- WHY: Marks full months that are far from the average (|Z-score| > 2).
--      With only 12 months and a clear season this is a simple flag,
--      not a statistical test: November is the run-up to Christmas.
-- ---------------------------------------------------------------
WITH monthly AS (
    SELECT
        strftime('%Y-%m', InvoiceDate) AS month,
        ROUND(SUM(Revenue), 2)         AS total_revenue
    FROM sales
    GROUP BY month
    HAVING MAX(date(InvoiceDate)) < (SELECT MAX(date(InvoiceDate)) FROM sales)
),
stats AS (
    SELECT
        AVG(total_revenue)                    AS mean_rev,
        -- SQLite has no STDDEV, so we compute it manually
        SQRT(AVG(total_revenue * total_revenue) -
             AVG(total_revenue) * AVG(total_revenue)) AS stddev_rev
    FROM monthly
)
SELECT
    m.month,
    m.total_revenue,
    s.mean_rev,
    s.stddev_rev,
    ROUND(
        (m.total_revenue - s.mean_rev) / NULLIF(s.stddev_rev, 0), 2
    ) AS z_score,
    CASE
        WHEN ABS((m.total_revenue - s.mean_rev) / NULLIF(s.stddev_rev, 0)) > 2
        THEN 'ANOMALY'
        ELSE 'Normal'
    END AS flag
FROM monthly m, stats s
ORDER BY m.month;
