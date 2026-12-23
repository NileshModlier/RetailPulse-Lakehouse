# Medallion design

RetailPulse uses one Lakeflow pipeline, `retailpulse_medallion`, on serverless compute. Bronze, silver, and gold are folders and table-name prefixes inside that pipeline. Free Edition allows one active pipeline per pipeline type, so each layer is not its own pipeline.

```mermaid
flowchart LR
  files[Landing files in a Unity Catalog volume] --> bronze[Bronze streaming tables]
  bronze --> silver[Silver streaming tables]
  silver --> gold[Gold materialized views]
  gold --> uc[Unity Catalog schema]
```

## Layers

| Layer | Kind | Transformation | Consumers |
| --- | --- | --- | --- |
| Bronze | Streaming table | Read landed files and attach `_ingest_timestamp` and `_source_file` | Silver only |
| Silver | Streaming table and AUTO CDC | Apply `valid_order_id`, `known_status`, and `sensible_time`. Quarantine failures. SCD Type 1 orders and SCD Type 2 products | Gold, and analysts who need current orders or product history |
| Gold | Materialized view | Daily revenue, seller delivery, customer RFM, review trend, and observed price | Executives, through Genie and the gold dashboards |

Bronze is append-oriented. It keeps source records that fail a business rule so silver can record or drop them. Silver is the first dataset allowed to assume a type and a primary key. Gold reads silver tables and is rebuilt as a materialized view so the grain stays consistent with the contract. `gold.customer_geo` adds the state row filter and the ZIP prefix mask. The policy is in `docs/governance.md`.

## Naming and layout

| Item | Pattern |
| --- | --- |
| Table | `{layer}_{entity}` |
| Python or SQL file | `pipelines/retailpulse/{layer}/{entity}.py` or `.sql` |
| Shared helpers | `src/retailpulse` |
| Published name | `${var.catalog}.${var.schema}.{layer}_{entity}` |

One entity per file. Python datasets use `from pyspark import pipelines as dp`. SQL datasets use `CREATE OR REFRESH STREAMING TABLE` or `CREATE OR REFRESH MATERIALIZED VIEW`.

Streaming silver tables read bronze with a streaming read. Gold materialized views read silver with a batch read. A downstream streaming read of a materialized view is outside this design.

## Pipeline settings that implement this model

| Setting | Value | Why |
| --- | --- | --- |
| `serverless` | `true` | Free Edition provides serverless compute only |
| Trigger | Omitted on the pipeline | The pipeline stays triggered. The daily cadence comes from the refresh job. A continuous pipeline is out of scope |
| `catalog` / `schema` | Bundle variables | Dev uses a personal schema; prod uses `retailpulse` |
| `channel` | `CURRENT` | Current Lakeflow runtime |
| Libraries | `bronze/**`, `silver/**`, `gold/**` | Python and SQL files in those directories |

The refresh job runs one `pipeline_task` against this pipeline. It does not issue `CREATE TABLE` or `INSERT`.

## Expectations

Order-event expectations and the AUTO CDC flows are specified in [silver-layer.md](silver-layer.md). Expectations live on the dataset, next to the query.

- Order-event rules drop the row from `silver.order_events_clean` and keep it on `silver.order_events_quarantine`.
- Silver referential mismatches are recorded and retained so gold can decide how to treat an unknown store or product.
- Gold grain checks fail the update when a key is duplicated.
- Bronze does not fail the update on a null business key.

`docs/data-contract.md` is the list of which constraints exist for each dataset.

## Identity and history

Silver business keys are the identifiers in the contract. Surrogate keys are introduced only by a contract change.

Master data (stores, products, promotions) keeps the latest conformed attributes for the key, plus enough history columns to explain a change when that dataset is implemented. Inventory keeps snapshot history in `silver_inventory`. `gold_inventory_position` keeps only the latest snapshot per store and product.

Sale lines in `silver_transactions` are facts. They are deduplicated to the contract key. They are not slowly changing dimensions.

## Schema evolution

Compatible additions follow the contract change policy. The pipeline does not set a custom `storage_root` or a `LOCATION` clause. Unity Catalog chooses the storage location. Free Edition does not support custom workspace storage locations.

## Worked sequence

When implementation starts, the first vertical slice is stores, because every other subject area references a store and the entity is small:

1. Land store files in the volume.
2. Add `bronze_stores`, then `silver_stores`, with the silver key expectation.
3. Leave gold untouched until `silver_transactions` exists for `gold_store_day_sales`.

That slice is not part of this phase.
