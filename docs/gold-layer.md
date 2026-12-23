# Gold layer

M3 publishes five materialized views in the Unity Catalog schema `gold`. They are the executive grain: daily revenue, seller delivery, customer RFM, review trend, and observed selling prices. Genie and four AI/BI dashboards read these tables.

The KPI functions in `src/retailpulse/gold.py` are the specification. `src/retailpulse/gold_sql.py` is the SQL the pipeline runs.

## Tables

| Table | Grain | KPI |
| --- | --- | --- |
| `gold.daily_sales` | Purchase date | Revenue |
| `gold.seller_delivery` | Seller | On-time rate, late share |
| `gold.customer_rfm` | `customer_unique_id` | Repeat customer rate, RFM segment |
| `gold.review_trend` | Review date | Review score |
| `gold.product_price_history` | Product and purchase date | Average selling price |

## KPI definitions

| KPI | Definition |
| --- | --- |
| Revenue | Sum of item `price`. Freight is `freight`, not revenue. Gross revenue is price plus freight. |
| On-time rate | Delivered orders with delivery date on or before the estimated date, divided by delivered orders. Use the ratio of sums, not the average of seller rates. |
| Late share | Delivered orders after the estimate, divided by delivered orders. On-time rate and late share add to 1. |
| Repeat customer rate | Customers with two or more orders, divided by customers. |
| Review score | Mean of scores 1 through 5. Across days, weight each day by `reviews`. |

Canceled and unavailable orders are removed from sales, RFM, and price history. Delivery metrics keep only orders whose current status is `delivered`. A seller with two items on one order is charged one delivery outcome. An order delivered to two sellers counts once for each seller.

Recency is the number of days between a customer's last purchase and the latest purchase date in the dataset. RFM scores are `NTILE(5)` with 5 as best. Ties break on `customer_unique_id`.

| Scores | Segment |
| --- | --- |
| R, F, and M all 4 or 5 | Champions |
| F at least 4 and R at least 3 | Loyal |
| R at most 2 and F at least 3 | At risk |
| M at least 4 and F at most 2 | Big spenders |
| R at least 4 and F at most 2 | Recent |
| R and F both at most 2 | Hibernating |
| Anything else | Core |

`gold.product_price_history` is the average price charged for a product on a day. `silver.products_history` remains the category and weight history.

## Inputs

JSON lines, one object per line, in managed volumes:

| Volume | Columns |
| --- | --- |
| `/Volumes/{catalog}/gold/order_items` | `order_id`, `order_item_id`, `product_id`, `seller_id`, `price`, `freight_value` |
| `/Volumes/{catalog}/gold/order_reviews` | `review_id`, `order_id`, `review_score`, `review_creation_date` |
| `/Volumes/{catalog}/gold/customers` | `customer_id`, `customer_unique_id`, `customer_state`, `customer_zip_code_prefix` |
| `/Volumes/{catalog}/gold/delivery_promises` | `order_id`, `estimated_delivery_ts` |

Order status, purchase time, and the delivered timestamp come from `silver.orders_current`. When the current status is `delivered`, `event_time` is the delivery time.

## Genie

`resources/retailpulse.genie.yml` is the RetailPulse Genie space.

| Piece | Where it lives |
| --- | --- |
| Table descriptions | `data_sources.tables[].description` |
| Business synonyms | Column `synonyms` and measure `synonyms` |
| Trusted SQL | `instructions.example_question_sqls` and `sql_snippets.measures` |
| Benchmark questions | `benchmarks.questions`, one SQL answer for each KPI |

Set `warehouse_id` in `databricks.yml` to the Free Edition SQL warehouse before deploy. The space uses the direct deployment engine.

## Dashboards

| Dashboard | Table | What it shows |
| --- | --- | --- |
| Revenue Analysis | `daily_sales` | Revenue, orders, average order value, daily revenue |
| Delivery Analysis | `seller_delivery` | On-time rate, late share, delivered orders, late share by seller |
| Review Trends | `review_trend` | Review score, review count, low-score share, daily score |
| RFM Segmentation | `customer_rfm` | Repeat customer rate, customers, customers by segment |

Dashboard queries use the bare table name. The bundle sets the catalog and the `gold` schema on each dashboard.

```bash
python -m pytest tests/unit/test_gold.py
```
