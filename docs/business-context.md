# Business context

RetailPulse is a retail operations lakehouse. It is being built for a multi-store retailer that sells a catalog of products through physical stores. The warehouse answers operating questions from point-of-sale sales, store and product reference data, inventory snapshots, and promotions.

This document defines the retail subject areas that are still planned. Published tables and the access policy are in the data contract and in governance.md.

## Decisions the lakehouse supports

| Question | Grain the gold layer will use | Planned dataset |
| --- | --- | --- |
| What sold, in which store, on which day? | One row per store per day | `gold_store_day_sales` |
| How is each product selling over time? | One row per product per day | `gold_product_performance` |
| What is on hand, and where? | One row per store per product, latest snapshot | `gold_inventory_position` |

Gold rows are aggregates or current-state snapshots. They are not a system of record for the till. The system of record remains the landed source files. Silver holds one conformed row per business event or master-data entity.

## Subject areas

| Area | Business meaning | Planned landing |
| --- | --- | --- |
| Sales | A line on a point-of-sale transaction | `bronze_pos_transactions` |
| Stores | A selling location | `bronze_stores` |
| Products | An item that can be sold | `bronze_products` |
| Inventory | A counted or system on-hand quantity at a point in time | `bronze_inventory_snapshots` |
| Promotions | A price or offer that applies to a product for a period | `bronze_promotions` |

Promotion lift is a later question. The promotion subject area is in scope so silver can keep the offer calendar. No gold promotion dataset is contracted yet.

## Users

| User | Use |
| --- | --- |
| Store operations | Daily sales and on-hand position by store |
| Merchandising | Product sales and the promotion calendar |
| Data engineering | Pipeline health, expectation failures, and contract changes |

Access for Retail Admin, Analyst, and Regional Manager is in [governance.md](governance.md). Grants name those three roles and no one else. Free Edition has no account API, so the same roles can also be stored in `governance.principal_scope`.

## Source boundary

Sources arrive as files in a Unity Catalog volume. The pipeline reads those files. Lakeflow Connect database connectors that use change data capture are out of scope: their ingestion gateway runs on classic compute, which Free Edition does not provide.

The volume, file format, and arrival schedule are chosen when ingestion is implemented. Until then the contract names the datasets and their grain, not file layouts.

## Freshness target

The refresh job is defined with a daily trigger. Development deploys leave that trigger paused. A daily cadence matches store-day sales and inventory snapshots. Intraday freshness is a later decision and would still use the same triggered pipeline.

## Out of scope

- E-commerce clickstream, customer identity, and loyalty
- Pricing optimization and forecasting models
- Reverse ETL back to the point-of-sale system
- Multi-workspace promotion and a separate production account
