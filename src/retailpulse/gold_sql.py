"""Spark SQL for the gold materialized views.

The predicates match ``retailpulse.gold``. Purchase and event timestamps use
the replay format ``yyyy-MM-dd'T'HH:mm:ss``.
"""

_TS = "yyyy-MM-dd\\'T\\'HH:mm:ss"


def _day(column: str) -> str:
    return f"to_date(to_timestamp({column}, '{_TS}'))"


_PURCHASE_DAY = _day("o.purchase_ts")
_DELIVERED_DAY = _day("o.event_time")
_ESTIMATED_DAY = _day("p.estimated_delivery_ts")
_REVIEW_DAY = (
    "COALESCE("
    f"{_day('r.review_creation_date')}, "
    "to_date(r.review_creation_date, 'yyyy-MM-dd')"
    ")"
)

DAILY_SALES_SQL = f"""
SELECT
  {_PURCHASE_DAY} AS sale_date,
  COUNT(DISTINCT i.order_id) AS orders,
  COUNT(*) AS units,
  CAST(SUM(i.price) AS DECIMAL(18, 2)) AS revenue,
  CAST(SUM(i.freight_value) AS DECIMAL(18, 2)) AS freight,
  CAST(SUM(i.price + i.freight_value) AS DECIMAL(18, 2)) AS gross_revenue,
  CAST(SUM(i.price) / COUNT(DISTINCT i.order_id) AS DECIMAL(18, 2)) AS average_order_value
FROM order_items AS i
INNER JOIN silver.orders_current AS o
  ON i.order_id = o.order_id
WHERE o.status NOT IN ('canceled', 'unavailable')
  AND i.price IS NOT NULL
GROUP BY {_PURCHASE_DAY}
""".strip()

SELLER_DELIVERY_SQL = f"""
WITH delivered_items AS (
  SELECT
    i.seller_id,
    o.order_id,
    {_DELIVERED_DAY} AS delivered_date,
    {_ESTIMATED_DAY} AS estimated_date
  FROM order_items AS i
  INNER JOIN silver.orders_current AS o
    ON i.order_id = o.order_id
  INNER JOIN delivery_promises AS p
    ON p.order_id = o.order_id
  WHERE o.status = 'delivered'
    AND o.event_time IS NOT NULL
    AND p.estimated_delivery_ts IS NOT NULL
),
seller_orders AS (
  SELECT
    seller_id,
    order_id,
    MAX(delivered_date) AS delivered_date,
    MAX(estimated_date) AS estimated_date
  FROM delivered_items
  GROUP BY seller_id, order_id
)
SELECT
  seller_id,
  COUNT(*) AS delivered_orders,
  SUM(CASE WHEN delivered_date <= estimated_date THEN 1 ELSE 0 END) AS on_time_orders,
  SUM(CASE WHEN delivered_date > estimated_date THEN 1 ELSE 0 END) AS late_orders,
  CAST(SUM(CASE WHEN delivered_date <= estimated_date THEN 1 ELSE 0 END) AS DECIMAL(10, 4))
    / COUNT(*) AS on_time_rate,
  CAST(SUM(CASE WHEN delivered_date > estimated_date THEN 1 ELSE 0 END) AS DECIMAL(10, 4))
    / COUNT(*) AS late_share
FROM seller_orders
GROUP BY seller_id
""".strip()

CUSTOMER_RFM_SQL = f"""
WITH lines AS (
  SELECT
    c.customer_unique_id,
    i.order_id,
    {_PURCHASE_DAY} AS purchase_date,
    CAST(i.price AS DECIMAL(18, 2)) AS price
  FROM order_items AS i
  INNER JOIN silver.orders_current AS o
    ON i.order_id = o.order_id
  INNER JOIN customers AS c
    ON o.customer_id = c.customer_id
  WHERE o.status NOT IN ('canceled', 'unavailable')
    AND i.price IS NOT NULL
),
order_spend AS (
  SELECT
    customer_unique_id,
    order_id,
    purchase_date,
    SUM(price) AS order_revenue
  FROM lines
  GROUP BY customer_unique_id, order_id, purchase_date
),
anchor AS (
  SELECT MAX(purchase_date) AS as_of_date
  FROM order_spend
),
customers_agg AS (
  SELECT
    s.customer_unique_id,
    COUNT(*) AS frequency,
    CAST(SUM(s.order_revenue) AS DECIMAL(18, 2)) AS monetary,
    MAX(s.purchase_date) AS last_purchase_date,
    MIN(s.purchase_date) AS first_purchase_date,
    DATEDIFF(a.as_of_date, MAX(s.purchase_date)) AS recency_days
  FROM order_spend AS s
  CROSS JOIN anchor AS a
  GROUP BY s.customer_unique_id, a.as_of_date
),
scored AS (
  SELECT
    customer_unique_id,
    recency_days,
    frequency,
    monetary,
    last_purchase_date,
    first_purchase_date,
    frequency >= 2 AS is_repeat,
    6 - NTILE(5) OVER (ORDER BY recency_days ASC, customer_unique_id) AS r_score,
    6 - NTILE(5) OVER (ORDER BY frequency DESC, customer_unique_id) AS f_score,
    6 - NTILE(5) OVER (ORDER BY monetary DESC, customer_unique_id) AS m_score
  FROM customers_agg
)
SELECT
  customer_unique_id,
  recency_days,
  frequency,
  monetary,
  last_purchase_date,
  first_purchase_date,
  is_repeat,
  r_score,
  f_score,
  m_score,
  CASE
    WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
    WHEN f_score >= 4 AND r_score >= 3 THEN 'Loyal'
    WHEN r_score <= 2 AND f_score >= 3 THEN 'At risk'
    WHEN m_score >= 4 AND f_score <= 2 THEN 'Big spenders'
    WHEN r_score >= 4 AND f_score <= 2 THEN 'Recent'
    WHEN r_score <= 2 AND f_score <= 2 THEN 'Hibernating'
    ELSE 'Core'
  END AS rfm_segment
FROM scored
""".strip()

REVIEW_TREND_SQL = f"""
SELECT
  {_REVIEW_DAY} AS review_date,
  COUNT(*) AS reviews,
  CAST(ROUND(AVG(r.review_score), 2) AS DECIMAL(10, 2)) AS average_score,
  SUM(CASE WHEN r.review_score = 1 THEN 1 ELSE 0 END) AS score_1,
  SUM(CASE WHEN r.review_score = 2 THEN 1 ELSE 0 END) AS score_2,
  SUM(CASE WHEN r.review_score = 3 THEN 1 ELSE 0 END) AS score_3,
  SUM(CASE WHEN r.review_score = 4 THEN 1 ELSE 0 END) AS score_4,
  SUM(CASE WHEN r.review_score = 5 THEN 1 ELSE 0 END) AS score_5,
  CAST(SUM(CASE WHEN r.review_score <= 2 THEN 1 ELSE 0 END) AS DECIMAL(10, 4))
    / COUNT(*) AS low_score_share
FROM order_reviews AS r
WHERE r.review_score BETWEEN 1 AND 5
GROUP BY {_REVIEW_DAY}
""".strip()

PRODUCT_PRICE_HISTORY_SQL = f"""
SELECT
  i.product_id,
  {_PURCHASE_DAY} AS sale_date,
  COUNT(*) AS units,
  CAST(SUM(i.price) AS DECIMAL(18, 2)) AS revenue,
  CAST(MIN(i.price) AS DECIMAL(18, 2)) AS min_price,
  CAST(MAX(i.price) AS DECIMAL(18, 2)) AS max_price,
  CAST(SUM(i.price) / COUNT(*) AS DECIMAL(18, 2)) AS average_price
FROM order_items AS i
INNER JOIN silver.orders_current AS o
  ON i.order_id = o.order_id
WHERE o.status NOT IN ('canceled', 'unavailable')
  AND i.price IS NOT NULL
GROUP BY i.product_id, {_PURCHASE_DAY}
""".strip()
