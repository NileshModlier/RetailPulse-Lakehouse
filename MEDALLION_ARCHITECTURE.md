# Medallion Architecture

**How data moves from landed files to executive tables in one Lakeflow pipeline, what each layer promises, and where the design as built differs from the design as documented**

> **Evidence boundary.** Layer contents come from `pipelines/retailpulse`, `resources/retailpulse.pipeline.yml`, and the job definition. The pipeline is **defined** and has no recorded run. The bronze folder declares **no datasets**, and **Auto Loader isn't used**: silver reads the landing JSON directly with a schema-typed streaming read. Statements about Databricks behaviour cite Databricks documentation checked on 29 November 2026.

---

## 1. As built

```mermaid
flowchart TB
  subgraph Volumes["Unity Catalog managed volumes"]
    V1[(silver/olist_orders<br/>orders CSV)]
    V2[(silver/order_events<br/>JSON batches)]
    V3[(silver/product_changes<br/>JSON lines)]
    V4[(gold/order_items · order_reviews<br/>customers · delivery_promises)]
  end
  J[[retailpulse_refresh job]] -->|task 1: replay| V1
  V1 -->|Python, clears then writes| V2
  J -->|task 2: full refresh| P
  subgraph P["Pipeline retailpulse_medallion (serverless, triggered)"]
    B[bronze: no datasets]
    S1[silver.order_events_clean<br/>streaming table]
    S2[silver.order_events_quarantine<br/>streaming table]
    S3[silver.orders_current<br/>AUTO CDC SCD1]
    S4[silver.products_history<br/>AUTO CDC SCD2]
    G1[gold.daily_sales · seller_delivery<br/>customer_rfm · review_trend<br/>product_price_history]
    G2[gold.customer_geo<br/>row filter + mask]
    S1 --> S3
    S3 --> G1
  end
  V2 -->|readStream.json| S1
  V2 -->|readStream.json| S2
  V3 -->|readStream.json| S4
  V4 -->|spark.read.json| G1
  V4 -->|spark.read.json| G2
  J -->|task 3: checks| C[(governance.check_results)]
```

## 2. Layers

| Layer | Datasets | Kind | Promise | Status |
| --- | --- | --- | --- | --- |
| Landing | 7 managed volumes | Files | What arrived, as files | Defined |
| Bronze | None | — | Documented as "an append of what landed" with `_ingest_timestamp` and `_source_file` | **Not built** |
| Silver | `order_events_clean`, `order_events_quarantine`, `orders_current`, `products_history` | Streaming tables, two of them AUTO CDC targets | First typed contract. Every event is either clean or quarantined with reasons. One current row per order. Versioned product attributes | Defined |
| Gold | `daily_sales`, `seller_delivery`, `customer_rfm`, `review_trend`, `product_price_history`, `customer_geo` | Materialized views | One row per contracted grain. KPI definitions match the Python specification | Defined, SQL Reproduced |

Gold views read silver with batch reads, and read the four gold input volumes as plain JSON. Those four inputs are pipeline views (`order_items`, `order_reviews`, `customers`, `delivery_promises`) and are not published.

## 3. Why one pipeline

Free Edition allows one active pipeline per pipeline type, so bronze, silver, and gold are folders inside `retailpulse_medallion` rather than separate pipelines. That has a useful side effect: Lakeflow resolves the whole graph, so gold always reads a consistent silver from the same update.

| Setting | Value | Reason |
| --- | --- | --- |
| `serverless` | `true` | Free Edition has serverless compute only |
| `channel` | `CURRENT` | Current runtime |
| Trigger | None on the pipeline | The job owns the daily cadence |
| `catalog`, `schema` | Bundle variables | `dev` uses `{user}_retailpulse`, `prod` uses `retailpulse` |
| Publishing | Fully qualified names `silver.*` and `gold.*` | Tables land in fixed schemas regardless of target (see F3) |
| Libraries | Globs for `bronze/**`, `silver/**`, `gold/**` | One entity per file |
| Environment | Editable install of the bundle root | Dataset code imports `retailpulse` |
| Configuration | Seven volume paths under `retailpulse.*` keys | Code reads paths with `spark.conf.get` |

## 4. Streaming tables or materialized views

| Choice | Where | Why it fits |
| --- | --- | --- |
| Streaming table | Silver events | Append-only input, processed once per file. Needed as the source of AUTO CDC, which requires a streaming source |
| AUTO CDC target | `orders_current`, `products_history` | Upserts and history with sequencing, without hand-written `MERGE` |
| Materialized view | All of gold | Aggregates must be recomputed when inputs change. A streaming table would only append |

Databricks documents that materialized views refresh incrementally only on serverless and only from supported sources such as Delta tables, materialized views, and streaming tables. **Volumes aren't supported sources**, and `SUM` or `AVG` over `DOUBLE` can force a full recompute, while casting to `DECIMAL` allows incremental refresh. Every gold view here reads volume files and sums `DOUBLE` prices, so each refresh is a full recompute. The job also runs the pipeline with `full_refresh: true` (next section), so incrementality wouldn't apply anyway today.

## 5. The daily full refresh

The replay task deletes `batch_*.json` and writes a new set with the **same file names**. A file stream remembers processed files by path, so a normal update would skip them. The job therefore sets `full_refresh: true`, which clears and rebuilds every streaming table, both AUTO CDC targets, and all views on every run.

| Consequence | Effect |
| --- | --- |
| No incremental processing | Run time and cost grow with all history, not with the day's change |
| AUTO CDC rebuilt from scratch daily | Late-arrival handling still works within a run, but no state survives between runs |
| History depends on files | `products_history` can only be rebuilt while every change file stays in its volume |
| Simple to reason about | Every run is a deterministic function of the files present |

This suits Olist's size: the public orders file has roughly 99,000 orders. It won't suit a growing feed (F8).

## 6. As documented versus as built

| Repository document says | Code does | Note |
| --- | --- | --- |
| "Bronze streaming tables" read landed files and add `_ingest_timestamp` and `_source_file` | Bronze has only `_layer.py`. Silver reads landing JSON directly. No ingest metadata | F7 |
| Datasets are named `{layer}_{entity}` in `${catalog}.${schema}` | Datasets are `silver.<entity>` and `gold.<entity>` in fixed schemas | F18 |
| `docs/architecture.md`: "No datasets are implemented yet" | Silver and gold are implemented | F18 |
| Retail store subject areas (POS, stores, inventory, promotions) | Olist e-commerce entities | Planned, F18 |

## 7. Target design

```mermaid
flowchart LR
  L[(Landing volume<br/>append-only, unique file names)] -->|Auto Loader<br/>cloudFiles| B[bronze.order_events_raw<br/>+ _metadata.file_path, ingest time<br/>+ _rescued_data]
  B --> S[silver clean + quarantine]
  S -->|AUTO CDC| C[silver current / history]
  C --> G[gold MVs over Delta<br/>DECIMAL sums: incremental]
```

1. Have replay write **new, uniquely named** batch files (for example, named by run id) instead of overwriting.
2. Add a bronze streaming table with Auto Loader (`cloudFiles`) over the volume. It records file path and ingest time, keeps unparseable data in `_rescued_data`, and tracks processed files in its checkpoint. Auto Loader processes each file path exactly once by default.
3. Remove `full_refresh: true`, so updates are incremental and AUTO CDC keeps state between runs.
4. Land the gold inputs into bronze tables too, so gold reads Delta and can refresh incrementally. Cast money to `DECIMAL` (which also fixes F1).
5. Publish dev to separate schemas (for example `{user}_silver`) to end the dev and prod overlap (F3).

## 8. Findings

| ID | Severity | Finding |
| --- | --- | --- |
| F3 | High | Both targets publish to the same `silver`, `gold`, and `governance` schemas. Destroying `dev` drops them, according to the repository's own docs. Both pipelines also define the same table names |
| F7 | Medium | Bronze is empty and Auto Loader isn't used. No ingest metadata, no raw retention, no rescued-data column |
| F8 | Medium | Every run is a full refresh. Gold reads volumes and sums `DOUBLE`, so it can't refresh incrementally |
| F18 | Low | Repository docs disagree with the code on naming, bronze, and implementation status |
