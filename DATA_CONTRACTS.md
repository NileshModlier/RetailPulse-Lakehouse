# Data Contracts

**The event contract, every published dataset's grain, key, and columns, the inputs nobody has specified yet, and the rules for changing any of them**

> **Evidence boundary.** Columns and types are read from the pipeline code, `src/retailpulse`, and the SQL in this repository, not from a running workspace. The repository's own contract is `docs/data-contract.md`. This document extends it with exact columns, input formats, and the gaps found on 29 November 2026. Formats marked **proposed** don't exist in the repository.

---

## 1. Contract layers

```mermaid
flowchart LR
  A[Olist orders CSV] -->|M1 event contract| B[JSON batch documents]
  B -->|silver contract| C[clean · quarantine · current · history]
  I[Gold input files<br/>format unspecified] -->|gold contract| D[KPI views · customer_geo]
  C --> D
  D -->|semantic contract| E[Genie measures · dashboards]
```

| Contract | Owner (from the repository) | Enforced by |
| --- | --- | --- |
| Event | Data engineering | `events.py` and 8 tests |
| Silver | Data engineering, with merchandising review of product meaning | Expectations, quarantine guard, AUTO CDC keys |
| Gold | Store operations and merchandising, implemented by data engineering | Python specification, 9 tests, the daily revenue check |
| Semantic | Not assigned | Genie measures and benchmarks, dashboard expressions |

## 2. Event contract (M1)

One event is one status of one order. Fields are written in this order.

| Field | Type | Rule |
| --- | --- | --- |
| `event_id` | string (UUID) | UUID5 of `{order_id}:{status}` in namespace `6f9c2a4e-1b7d-4e8a-9c3f-5d2b8a7e4c10`. Never change the namespace |
| `order_id` | string | Olist order id, 32 hex characters |
| `customer_id` | string | Copied to every event of the order |
| `status` | string | One of 8 statuses |
| `status_rank` | int | 1 `created` · 2 `approved` · 3 `invoiced` · 4 `processing` · 5 `shipped` · 6 `delivered` · 7 `canceled` · 8 `unavailable` |
| `purchase_ts` | string | `YYYY-MM-DDTHH:MM:SS` |
| `event_time` | string | When this status is known to have happened, same format |
| `source` | string | Always `olist_orders_dataset` |

Batch document:

```json
{ "batch_id": "000001", "source": "olist_orders_dataset", "event_count": 1000, "events": [ ... ] }
```

| Rule | Detail |
| --- | --- |
| Emission | `created` always. `approved`, `shipped`, `delivered` only when their timestamp exists. The current status always, at the latest lower-ranked time. No invented intermediate statuses |
| Ordering | Within an order by `status_rank`. Across orders by `event_time`, then `status_rank`, then `order_id` |
| Missing values | Blank, `null`, `none`, `nan` |
| Spelling | `cancelled` on input becomes `canceled` |
| Determinism | Same row, same ids. Input order doesn't change output (tested) |

## 3. Silver

| Table | Kind | Grain | Key | Columns |
| --- | --- | --- | --- | --- |
| `silver.order_events_clean` | Streaming table | One event that passed every rule | `event_id` | The 8 event fields |
| `silver.order_events_quarantine` | Streaming table | One event that failed a rule | Source event | The 8 event fields plus `failed_rules array<string>` |
| `silver.orders_current` | AUTO CDC SCD Type 1 | One current row per order | `order_id` | The 8 event fields, from the winning event |
| `silver.products_history` | AUTO CDC SCD Type 2 | One product version | `product_id`, `__START_AT` | `product_id`, `category_name`, `weight_g bigint`, `event_time`, `change_rank int`, `__START_AT`, `__END_AT` |

`__START_AT` and `__END_AT` take the data type of `sequence_by`, which Databricks documents. Here that's a struct of `(event_time, change_rank)`, not a timestamp (see [AUTO_CDC](AUTO_CDC.md)).

Expectation severity, from the repository:

| Layer | Fails the update | Records or drops |
| --- | --- | --- |
| Silver events | A quarantine row with an empty `failed_rules` | Rule failures go to quarantine and are dropped from clean |
| Gold | Documented as "two rows for the contracted grain", **not implemented** as an expectation | `customer_geo` drops a null `customer_id` |

## 4. Gold

| Table | Grain | Key | Columns |
| --- | --- | --- | --- |
| `gold.daily_sales` | One purchase date | `sale_date` | `orders`, `units`, `revenue`, `freight`, `gross_revenue`, `average_order_value` (money as `DECIMAL(18,2)`) |
| `gold.seller_delivery` | One seller | `seller_id` | `delivered_orders`, `on_time_orders`, `late_orders`, `on_time_rate`, `late_share` |
| `gold.customer_rfm` | One person | `customer_unique_id` | `recency_days`, `frequency`, `monetary`, `last_purchase_date`, `first_purchase_date`, `is_repeat`, `r_score`, `f_score`, `m_score`, `rfm_segment` |
| `gold.review_trend` | One review date | `review_date` | `reviews`, `average_score`, `score_1` to `score_5`, `low_score_share` |
| `gold.product_price_history` | One product on one purchase date | `product_id`, `sale_date` | `units`, `revenue`, `min_price`, `max_price`, `average_price` |
| `gold.customer_geo` | One customer id | `customer_id` | `customer_unique_id`, `customer_state`, `customer_zip_code_prefix` (masked) |

KPI rules (from `src/retailpulse/gold.py`):

| KPI | Rule |
| --- | --- |
| Revenue | Sum of item `price`. Freight is separate. `gross_revenue = revenue + freight` |
| Excluded orders | Current status `canceled` or `unavailable` leave sales, RFM, and price history |
| On-time | Delivered orders with delivery date on or before the estimated date. One outcome per seller per order |
| Rates across sellers or days | Ratio of sums, never the average of rates |
| Repeat customer | `frequency >= 2`, counted per `customer_unique_id` |
| Review score | Scores 1 to 5 only. Weighted by review count across days |
| RFM scores | `NTILE(5)` with 5 best. Ties broken by `customer_unique_id`. Recency against the latest purchase date in the data |

## 5. Inputs: the unspecified part

Only the orders CSV has a producer (the replay task). The other five inputs have columns in the docs but **no producer and no stated format** (F6).

| Volume | Columns | Format the SQL accepts | Olist's native format | Proposed contract |
| --- | --- | --- | --- | --- |
| `silver/product_changes` | `product_id`, `category_name`, `weight_g`, `event_time`, `change_rank` | `event_time` compared as a string | No product change feed exists in Olist | Name the producer, or mark SCD2 as demonstration-only |
| `gold/order_items` | `order_id`, `order_item_id`, `product_id`, `seller_id`, `price`, `freight_value` | Numbers as JSON numbers | CSV | JSON lines, money as strings with 2 decimals, read as `DECIMAL(18,2)` |
| `gold/order_reviews` | `review_id`, `order_id`, `review_score`, `review_creation_date` | `YYYY-MM-DDTHH:MM:SS`, or `YYYY-MM-DD` only with ANSI off | `YYYY-MM-DD HH:MM:SS` | One format, parsed with `try_to_timestamp` |
| `gold/customers` | `customer_id`, `customer_unique_id`, `customer_state`, `customer_zip_code_prefix` | Strings | CSV, ZIP prefix as 5 digits | ZIP prefix kept as a string to keep leading zeros |
| `gold/delivery_promises` | `order_id`, `estimated_delivery_ts` | `YYYY-MM-DDTHH:MM:SS` | `YYYY-MM-DD HH:MM:SS` in the orders CSV | Emit from the replay task, which already reads that column and ignores it |

Why this matters, reproduced locally: with Olist's native dates, `review_trend` and `seller_delivery` either raise `CANNOT_PARSE_TIMESTAMP` (ANSI on) or return wrong numbers silently (ANSI off: 0 on-time orders for every seller, one null review date). See [DATA_QUALITY](DATA_QUALITY.md) §5.

## 6. Governance and operational tables

| Object | Kind | Grain | Notes |
| --- | --- | --- | --- |
| `governance.principal_scope` | Table | One role assignment | `principal`, `role`, `allowed_state`. Not owned by the pipeline. Created by SQL |
| `governance.customers_admin` / `_analyst` / `_regional` | Views | One customer | Over `gold.customer_geo` |
| `governance.allow_customer_state` | Function | — | Row filter |
| `governance.mask_zip_prefix` | Function | — | Column mask with `customer_state` as a second input |
| `governance.check_results` | Table | One check per run | `checked_at` (string), `check_name`, `passed`, `observed`, `expected`. Created implicitly by the job's first append, **not in the contract** (F15) |

## 7. Change policy

From `docs/data-contract.md`:

1. Adding a nullable column is compatible.
2. Renaming, dropping, or retyping a contracted column is breaking and lands with the contract change.
3. Bronze keeps the landed payload and adds ingest metadata. It never drops source columns.
4. Silver is the first typed business contract.
5. Any gold grain change is breaking, even if only facts are added.

Additions recommended here:

| Rule | Why |
| --- | --- |
| Version the event contract (`schema_version` in the batch document) | Lets silver accept two versions during a migration |
| Changing the UUID5 namespace or id recipe is a new contract | Every downstream key would change |
| Changing the `sequence_by` columns needs a full refresh and a note | AUTO CDC results depend on them |
| Add Genie measures and dashboard expressions to the contract | They define KPIs for users as much as the SQL does |

## 8. Contract tests that exist and that are missing

| Exists (Run) | Missing |
| --- | --- |
| Event fields, order, ids, emission rules | A parity test that runs the gold SQL in Spark against the Python specification (F13) |
| Rule predicates and SQL expressions built from the same constants | A test that the expectations behave the same with ANSI on (F2) |
| SCD apply semantics on synthetic events | A schema check of each input volume before the pipeline runs |
| Genie and dashboards reference the gold tables | A gold-grain uniqueness expectation that fails the update |

## 9. Findings

| ID | Severity | Finding |
| --- | --- | --- |
| F2 | High | Input timestamp formats are unspecified, and the SQL accepts only one of them |
| F6 | Medium | Five inputs have no producer. `products_history` has no source data in this project |
| F15 | Low | `governance.check_results` isn't in the contract or the bundle |
| F18 | Low | The repository's naming rule (`{layer}_{entity}`) doesn't match the published names |
