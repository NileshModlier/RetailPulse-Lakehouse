# Data contract

Status: the M2 silver tables below are implemented. The retail subject-area tables further down remain planned. A planned dataset is added to `pipelines/retailpulse` only after its row in this contract is still accurate, including grain, key, and expectation severity.

The M1 order-event contract is the input to silver. Replay output is JSON on disk, specified in [replay-engine.md](replay-engine.md). Silver rules, quarantine, and AUTO CDC are specified in [silver-layer.md](silver-layer.md). Gold KPIs and the Genie space are specified in [gold-layer.md](gold-layer.md). Roles, masks, and state filters are specified in [governance.md](governance.md). The refresh job and its checks are specified in [delivery.md](delivery.md).

The pipeline publishes planned medallion datasets to `${var.catalog}.${var.schema}`. The M2 tables are published to `${var.catalog}.silver`. The M3 tables and `gold.customer_geo` are published to `${var.catalog}.gold`. Governance functions and views are in `${var.catalog}.governance`.

## Implemented silver tables

| Name | Kind | Grain | Key | Source |
| --- | --- | --- | --- | --- |
| `silver.order_events_clean` | Streaming table | One order event that passed every quality rule | `event_id` | M1 JSON batches |
| `silver.order_events_quarantine` | Streaming table | One order event that failed a quality rule | Source event | M1 JSON batches |
| `silver.orders_current` | AUTO CDC SCD Type 1 | One current row per order | `order_id` | `silver.order_events_clean` |
| `silver.products_history` | AUTO CDC SCD Type 2 | One product version | `product_id`, `__START_AT` | Product change JSON lines |

Expectations on `silver.order_events_clean`, enforced with drop, are `valid_order_id`, `known_status`, and `sensible_time`. Rows that fail are written to `silver.order_events_quarantine` with `failed_rules`. `silver.orders_current` sequences by `event_time`, then `status_rank`. `silver.products_history` sequences by `event_time`, then `change_rank`, and tracks `category_name` and `weight_g`.

## Implemented gold tables

| Name | Kind | Grain | Key | KPI |
| --- | --- | --- | --- | --- |
| `gold.daily_sales` | Materialized view | One purchase date | `sale_date` | Revenue, the sum of item price |
| `gold.seller_delivery` | Materialized view | One seller | `seller_id` | On-time rate and late share |
| `gold.customer_rfm` | Materialized view | One person | `customer_unique_id` | Repeat customer rate and RFM segment |
| `gold.review_trend` | Materialized view | One review date | `review_date` | Review score |
| `gold.product_price_history` | Materialized view | One product and purchase date | `product_id`, `sale_date` | Average selling price |

Revenue excludes freight. An order is on time when its delivery date is on or before `estimated_delivery_ts`. Repeat customers have a frequency of at least 2. Review scores outside 1 through 5 are dropped.

## Implemented governance

| Name | Kind | Grain | Key | Protection |
| --- | --- | --- | --- | --- |
| `gold.customer_geo` | Materialized view | One customer | `customer_id` | State row filter and ZIP prefix mask |
| `governance.principal_scope` | Table | One role assignment | `principal`, `role`, `allowed_state` | Who may see which state |
| `governance.customers_admin` | View | One customer | `customer_id` | Retail Admin only |
| `governance.customers_analyst` | View | One customer | `customer_id` | Analyst and Retail Admin, ZIP masked for an analyst |
| `governance.customers_regional` | View | One customer | `customer_id` | Assigned states only |

`customer_zip_code_prefix`, `customer_id`, and `customer_unique_id` carry the Unity Catalog tag `pii`. `gold.customer_rfm` is granted to Retail Admin and Analyst. A Regional Manager does not receive it, because that table has a person id and no state.

## Contract rules

Every implemented dataset carries these fields in this document:

| Field | Rule |
| --- | --- |
| Name | `{layer}_{entity}`, lowercase snake case |
| Layer | `bronze`, `silver`, or `gold` |
| Kind | Streaming table or materialized view |
| Grain | One sentence that states what one row represents |
| Key | Columns that identify one row at that grain |
| Source | Upstream dataset or landing path |
| Refresh | Triggered pipeline update |
| Expectations | Constraints that fail the update, and constraints that only record a violation |
| Change policy | How columns may change |

Change policy for the whole lakehouse:

- Adding a nullable column is compatible.
- Renaming, dropping, or changing the type of a contracted column is a breaking change and lands in the same change as this document.
- Bronze keeps the landed payload and adds ingest metadata. It does not drop source columns.
- Silver is the first typed business contract.
- Gold grain changes are breaking even when the column list is only extended with facts.

## Ingest metadata

Bronze datasets add these columns. They are pipeline-generated, not source fields.

| Column | Meaning |
| --- | --- |
| `_ingest_timestamp` | Timestamp when the pipeline read the record |
| `_source_file` | Landing file name |

## Expectation severity

| Layer | Fail the update | Record only |
| --- | --- | --- |
| Bronze | Unreadable input handled by the pipeline runtime | Null or duplicate business keys stay in bronze |
| Silver | Null primary key, or a cast that would drop a quantity or amount | Referential values with no matching master row |
| Gold | Two rows for the contracted grain | Empty aggregates for a store-day with no sales, once that measure exists |

Silver is where a row is dropped or the update fails. Bronze remains an append of what landed.

## Planned datasets

### Bronze

| Name | Kind | Grain | Key | Source |
| --- | --- | --- | --- | --- |
| `bronze_pos_transactions` | Streaming table | One landed point-of-sale line | Source record identity, once the file layout is defined | Volume landing |
| `bronze_stores` | Streaming table | One landed store record | Source store identifier | Volume landing |
| `bronze_products` | Streaming table | One landed product record | Source product identifier | Volume landing |
| `bronze_inventory_snapshots` | Streaming table | One landed inventory snapshot record | Source store, product, and snapshot identity | Volume landing |
| `bronze_promotions` | Streaming table | One landed promotion record | Source promotion identifier | Volume landing |

Column lists for bronze are fixed when the file layout is chosen. They are not guessed here.

### Silver

| Name | Kind | Grain | Key | Source |
| --- | --- | --- | --- | --- |
| `silver_transactions` | Streaming table | One conformed sale line | Transaction identifier plus line number | `bronze_pos_transactions` |
| `silver_stores` | Streaming table | One store | Store identifier | `bronze_stores` |
| `silver_products` | Streaming table | One product | Product identifier | `bronze_products` |
| `silver_inventory` | Streaming table | One store, product, and snapshot | Store identifier, product identifier, snapshot timestamp | `bronze_inventory_snapshots` |
| `silver_promotions` | Streaming table | One promotion | Promotion identifier | `bronze_promotions` |

Silver keys above are the business keys. Source column names that feed them are part of the file-layout change, not this workspace-setup contract.

### Gold

| Name | Kind | Grain | Key | Source |
| --- | --- | --- | --- | --- |
| `gold_store_day_sales` | Materialized view | One store on one calendar day | Store identifier, sale date | `silver_transactions` |
| `gold_product_performance` | Materialized view | One product on one calendar day | Product identifier, sale date | `silver_transactions` |
| `gold_inventory_position` | Materialized view | Latest on-hand quantity for one store and product | Store identifier, product identifier | `silver_inventory` |

Measures such as units, amount, and on-hand quantity are named in the implementation change that adds each gold dataset. The grain and key above are already binding.

## Ownership

| Layer | Owner |
| --- | --- |
| Bronze and the landing volume | Data engineering |
| Silver keys, types, and expectations | Data engineering, with merchandising review of product and promotion meaning |
| Gold grain and measures | Store operations and merchandising, implemented by data engineering |

## Quality checklist for a new dataset

1. Update the matching table in this document in the same change as the dataset file.
2. Set the kind to streaming table or materialized view as required by `docs/medallion-design.md`.
3. Declare the key expectations at the severity in the table above.
4. Publish through `retailpulse_medallion`. Do not create the table from a notebook or job.
