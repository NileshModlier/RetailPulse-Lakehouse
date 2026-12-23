# Interview Guide

**325 questions on Databricks, data engineering, CDC, the lakehouse, Unity Catalog, governance, and Genie, each answered with the principle and the RetailPulse evidence**

> **Evidence boundary.** Answers cite the RetailPulse repository as of 29 November 2026. The pipeline, AUTO CDC flows, governance SQL, Genie agent, job, and deploy are **defined but have never run on a Databricks workspace**. The 54 unit tests were **run** here and pass, and the gold SQL was **reproduced** in local PySpark 4.0.1 with synthetic data. **Auto Loader isn't used**, and the bronze layer is empty. Say this first in an interview. Databricks facts were checked against Databricks documentation where an answer depends on them, but product defaults change, so confirm numbers before quoting them.

---

## How to use this guide

Each answer has two parts. **Principle** is what a strong candidate says at any company. **In RetailPulse** is your evidence: the file, the rule, the trade-off, and what you'd change. Hiring managers usually follow up with "how do you know it works?", "what breaks at 100×?", and "what would you do differently?". The last questions in each section cover those.

| # | Section | Questions |
| ---: | --- | --- |
| 1 | [Databricks](#1-databricks-q1q100) | Q1–Q100 |
| 2 | [Data Engineering](#2-data-engineering-q101q150) | Q101–Q150 |
| 3 | [CDC](#3-cdc-q151q200) | Q151–Q200 |
| 4 | [Lakehouse](#4-lakehouse-q201q250) | Q201–Q250 |
| 5 | [Unity Catalog](#5-unity-catalog-q251q275) | Q251–Q275 |
| 6 | [Governance](#6-governance-q276q300) | Q276–Q300 |
| 7 | [Genie](#7-genie-q301q325) | Q301–Q325 |

### 60-second pitch

> "RetailPulse is a Databricks lakehouse built inside Free Edition's limits. The source is the public Olist order data, which comes as snapshots, so I wrote a replay engine that turns each order into the status events it can prove, with deterministic ids. One serverless Lakeflow pipeline applies three quality rules with a quarantine that names each failure, then AUTO CDC builds the current order as SCD Type 1 and product history as SCD Type 2, sequenced by business time so late events never roll an order backwards. Gold publishes five KPIs whose definitions are a tested Python specification, and the same formulas drive a Genie agent and four dashboards. Customer geography has a Unity Catalog row filter and ZIP mask with deny by default. A daily job re-derives revenue independently. It's defined as a bundle but hasn't run on a workspace yet. When I ran the SQL against the specification in local Spark, I found a cent-rounding bug that would fail the job's own check. The fix is casting prices to DECIMAL before summing."

---

## 1. Databricks (Q1–Q100)

Platform and compute (Q1–Q10), Lakeflow pipelines (Q11–Q30), Auto Loader (Q31–Q40), Delta Lake (Q41–Q55), Lakeflow Jobs (Q56–Q67), bundles (Q68–Q78), SQL and dashboards (Q79–Q86), performance and cost (Q87–Q94), judgement (Q95–Q100).

### Q1. What is the Databricks lakehouse, in one minute?

**Principle.** A lakehouse stores data in open table formats on object storage and serves both data engineering and analytics from it, with one governance layer. On Databricks that's Delta Lake (and Iceberg) tables, Spark and Photon compute, Unity Catalog for governance, and SQL warehouses, pipelines, and jobs on top.

**In RetailPulse.** Files land in Unity Catalog volumes, one Lakeflow pipeline publishes silver and gold tables, a SQL warehouse serves Genie and dashboards, and a Lakeflow Job runs it daily. All of it is defined in one bundle.

### Q2. Serverless or classic compute?

**Principle.** Serverless compute is managed by Databricks: it starts quickly, scales by itself, and has no cluster configuration. Classic compute runs in your cloud account and gives control over instance types, libraries, and networking. Choose serverless unless you need that control or a feature it lacks.

**In RetailPulse.** Serverless only, because Databricks Free Edition offers nothing else. The pipeline sets `serverless: true` and the job's Python tasks use a serverless environment (`environment_version: "2"`) with the project installed in editable mode.

### Q3. What limits did Free Edition impose, and how did the design respond?

**Principle.** Know the platform's limits before designing. They shape the architecture as much as requirements do.

**In RetailPulse.** Databricks documents one active pipeline per pipeline type, at most 5 concurrent job tasks per account, one 2X-Small warehouse, no custom storage locations, no Lakeflow Connect CDC connectors, no account console, and no SCIM. So: one pipeline for all layers, three sequential tasks, no `storage_root`, file landing instead of database CDC, and a `principal_scope` table as a fallback for groups.

### Q4. What is Photon?

**Principle.** Photon is Databricks' vectorized query engine written in C++. It speeds up SQL and DataFrame workloads, especially scans, joins, and aggregations, without code changes.

**In RetailPulse.** Photon is on by default for SQL warehouses, so Genie and dashboard queries benefit automatically. Nothing in the code depends on it.

### Q5. Workspace, metastore, catalog: what's the hierarchy?

**Principle.** An account holds workspaces and Unity Catalog metastores, usually one metastore per region. Workspaces attach to a metastore. Inside it: catalog, schema, then tables, views, volumes, functions, and models.

**In RetailPulse.** Free Edition gives one workspace and one metastore. The bundle takes an existing catalog as a variable (default `main`), because it can't create catalogs, and creates four schemas inside it.

### Q6. Notebook, Python file, or SQL file: where should code live?

**Principle.** Production logic belongs in version-controlled files with tests. Notebooks are good for exploration and demos. Pipelines accept Python and SQL source files directly.

**In RetailPulse.** No notebooks in the deployment path. Dataset definitions are `.py` files under `pipelines/retailpulse`, shared logic is the `retailpulse` package, job tasks are Python scripts, and exploration notebooks are gitignored.

### Q7. How does pipeline code import your own package?

**Principle.** Package shared code and install it into the pipeline environment, so dataset files stay small and the same code is unit-testable.

**In RetailPulse.** The pipeline's `environment.dependencies` installs the bundle root with `--editable ${workspace.file_path}`, and `root_path` is the repository root. Dataset files then `from retailpulse.quality import EXPECTATIONS`.

### Q8. What runtime version does the pipeline use, and why does it matter?

**Principle.** Pipelines run on a channel (`CURRENT` or `PREVIEW`) rather than a pinned runtime. The runtime decides defaults such as ANSI mode, which changes how bad data behaves.

**In RetailPulse.** `channel: CURRENT`. Databricks documents ANSI mode as on by default in Databricks Runtime 17.0 and above. In ANSI mode `to_timestamp` raises on bad input, so I'd confirm the channel's setting and use `try_to_timestamp` regardless (F2).

### Q9. How do you configure a pipeline without hard-coding paths?

**Principle.** Pass environment-specific values as pipeline configuration and read them in code. Keep catalog and schema as bundle variables.

**In RetailPulse.** Seven `retailpulse.*` keys hold volume paths, read with `spark.conf.get`. Catalog and schema come from `${var.catalog}` and `${var.schema}`.

### Q10. How do you keep cost predictable on Databricks?

**Principle.** Use triggered rather than continuous processing for daily data, serverless for spiky work, incremental processing where possible, and right-sized warehouses with auto-stop.

**In RetailPulse.** Triggered pipeline, a daily job, `max_concurrent_runs: 1`. The weak point is the daily full refresh, which reprocesses all history every run (F8). Free Edition also shuts compute down for the day when the quota is exceeded.

### Q11. What are Lakeflow pipelines?

**Principle.** Lakeflow pipelines (formerly Delta Live Tables) let you declare datasets (streaming tables, materialized views, views) and their queries. The runtime works out the dependency graph, orchestration, retries, checkpoints, and data quality metrics.

**In RetailPulse.** One pipeline, `retailpulse_medallion`, declares four silver streaming tables and six gold materialized views using `from pyspark import pipelines as dp`. There's no orchestration code inside it.

### Q12. Streaming table, materialized view, or view?

**Principle.** A streaming table processes each new input row once and suits append-only sources. A materialized view stores a query result and is refreshed so it reflects its sources, incrementally where possible. A pipeline view is a named query that isn't published.

**In RetailPulse.** Streaming tables for events (append-only, and required as the AUTO CDC source). Materialized views for every gold aggregate. Pipeline views for the four gold input files and for `product_changes`.

### Q13. How do you declare a streaming table in Python?

**Principle.** Decorate a function that returns a streaming DataFrame with `@dp.table`, or create an empty target with `dp.create_streaming_table` and attach flows to it.

**In RetailPulse.** `order_events_clean` is `@dp.table(name="silver.order_events_clean")` over `spark.readStream.schema(...).json(path)`. The AUTO CDC targets use `dp.create_streaming_table` followed by `dp.create_auto_cdc_flow`.

### Q14. How do expectations work?

**Principle.** Expectations are named SQL constraints on a dataset. `expect` keeps failing rows and records them, `expect_or_drop` removes them, and `expect_or_fail` stops the update. The `expect_all*` forms take a dictionary. Results appear in the pipeline's event log.

**In RetailPulse.** Three drop rules on clean, a fail rule on quarantine (`size(failed_rules) > 0`), and a drop rule on `customer_geo`.

### Q15. What's wrong with how the clean table uses its expectations?

**Principle.** Expectations should evaluate the raw rows, so their metrics reflect reality.

**In RetailPulse.** The function already filters with `.where(clean_where_sql())`, the same predicates, before the expectations see the rows. So the drop metrics are always zero and only the quarantine count shows problems (F5). Fix: remove the `.where` and let `expect_all_or_drop` do the dropping.

### Q16. How do you build a quarantine pattern?

**Principle.** Write rows that pass to one table and rows that fail to another, keeping the evidence and the reason. Make sure every row lands in exactly one place.

**In RetailPulse.** Two streams over the same files: clean takes `clean_where_sql()`, quarantine takes `NOT (...)` and adds `failed_rules`, built with `filter(array(CASE ... END), rule -> rule IS NOT NULL)`. Null-safe predicates guarantee every row is in one of the two.

### Q17. What's in the pipeline event log, and how do you query it?

**Principle.** The event log records updates, flow progress, row counts, expectation results, and errors. You can query it with the `event_log()` table-valued function, by pipeline id or by published table.

**In RetailPulse.** Nothing queries it yet (F10). I'd add a daily read of expectation metrics and flow row counts into a small history table, because the full refresh rebuilds the quarantine every day.

### Q18. Full refresh or a normal update?

**Principle.** A normal update processes only new input for streaming tables and refreshes materialized views. A full refresh clears streaming tables and their checkpoints and reprocesses all available input. It's expensive, and it loses data if the source no longer holds it.

**In RetailPulse.** The job uses `full_refresh: true` every day because replay rewrites batch files under the same names, and a file stream wouldn't reread them. It works for a static dataset but discards incrementality (F8).

### Q19. How do you protect a table from an accidental full refresh?

**Principle.** Set the table property `pipelines.reset.allowed = false` on streaming tables whose source has limited retention, such as a message bus. A full refresh then leaves them alone.

**In RetailPulse.** Not needed today, because every source file is retained. It would matter for `products_history` if product changes ever came from a feed that expires.

### Q20. Triggered or continuous pipeline?

**Principle.** Triggered pipelines process available data and stop. Continuous pipelines run all the time for low latency. Match the mode to the freshness requirement.

**In RetailPulse.** Triggered, with no trigger on the pipeline. The job owns the daily cadence, matching the repository's daily freshness target.

### Q21. How do you organise a medallion inside one pipeline?

**Principle.** Use folders and naming per layer, and let the pipeline resolve dependencies. Split into separate pipelines when ownership, cadence, or failure isolation differ.

**In RetailPulse.** One pipeline with library globs for `bronze/**`, `silver/**`, and `gold/**`, publishing into fixed `silver` and `gold` schemas. The Free Edition one-pipeline limit made this the only option.

### Q22. How does a pipeline publish to more than one schema?

**Principle.** In the default publishing mode, datasets can be published to multiple catalogs and schemas by using qualified names. The pipeline's catalog and schema are only defaults.

**In RetailPulse.** Datasets are named `silver.order_events_clean` and `gold.daily_sales`. The downside is that both bundle targets write the same names (F3).

### Q23. How do you unit-test pipeline code that needs a workspace to run?

**Principle.** Keep transformations in plain functions or SQL strings that you can test locally, and keep the pipeline file a thin wrapper.

**In RetailPulse.** `quality.py`, `cdc.py`, `gold.py`, and `governance.py` hold the rules, with 54 tests. The pipeline files import their SQL. The gap: no test executes that SQL, which is how F1 slipped through (F13).

### Q24. What does `@dp.view` do?

**Principle.** It defines a named query used inside the pipeline. It isn't published to Unity Catalog, so it can feed several datasets without storing data.

**In RetailPulse.** `order_items`, `order_reviews`, `customers`, `delivery_promises`, and `product_changes` are pipeline views over volume files.

### Q25. Batch read or streaming read inside a pipeline?

**Principle.** `spark.readStream` (or `STREAM(...)` in SQL) makes a dataset incremental. `spark.read` makes it a full read each time. Streaming tables need streaming sources. Materialized views use batch reads.

**In RetailPulse.** Silver uses streaming reads of the event batches. Gold views batch-read the input volumes and `silver.orders_current`.

### Q26. Why can't the pipeline create the governance functions?

**Principle.** Pipelines declare datasets. They don't run arbitrary DDL, such as creating functions or granting privileges.

**In RetailPulse.** `governance.functions.sql` must run before the pipeline publishes `customer_geo`, and `governance.access.sql` after. Both are manual today. A SQL task in the job could apply them idempotently.

### Q27. How would you add a row filter and mask to a pipeline dataset?

**Principle.** Pass `row_filter` and a schema with `MASK ... USING COLUMNS` when declaring the dataset. The functions must already exist in Unity Catalog.

**In RetailPulse.** `@dp.materialized_view(name="gold.customer_geo", schema=CUSTOMER_GEO_SCHEMA, row_filter="ROW FILTER governance.allow_customer_state ON (customer_state)")`, with the ZIP column masked by `mask_zip_prefix` using `customer_state`.

### Q28. What does development mode change for a pipeline?

**Principle.** Development settings favour fast iteration, for example by not retrying failures, while production settings favour reliability. Bundle development mode also prefixes resource names and pauses schedules.

**In RetailPulse.** The `dev` target uses `mode: development`, so the job and pipeline names are prefixed and the daily trigger is paused. The schema prefix is deliberately skipped.

### Q29. What's the biggest pipeline risk you'd fix first?

**Principle.** Fix whatever makes the first scheduled run fail or report wrong numbers.

**In RetailPulse.** F1: `average_order_value` is computed in `DOUBLE`, so the job's revenue check fails on cent rounding. Then F2, the single-format timestamp parsing.

### Q30. How would you prove the pipeline works on Databricks?

**Principle.** Run it on representative data, check outputs against an independent calculation, and keep the evidence.

**In RetailPulse.** Deploy `dev`, run the job, and keep the `check_results` rows, the event-log expectation metrics, an access test per role, and the Genie answers to the sample questions. That closes F4.

### Q31. What is Auto Loader?

**Principle.** Auto Loader is the `cloudFiles` streaming source. It discovers new files in cloud storage or Unity Catalog volumes and processes each one once, tracking what it has ingested in the stream's checkpoint. It also handles schema inference and evolution.

**In RetailPulse.** It **isn't used**. Silver reads the event batches with a plain `spark.readStream.schema(...).json(path)`. The repository says that was deliberate for the replay milestone, and names Auto Loader as the next step.

### Q32. Why would you choose Auto Loader over a plain file stream?

**Principle.** It scales file discovery to millions of files, evolves schemas, rescues unexpected data into `_rescued_data`, exposes file metadata, and has well-defined exactly-once semantics for immutable files.

**In RetailPulse.** It would give bronze the ingest metadata the contract promises (`_ingest_timestamp`, `_source_file`), and keep malformed fields instead of nulling them. Both are missing today (F7).

### Q33. Does Auto Loader reprocess a file that's overwritten?

**Principle.** By default no: Databricks documents that with `cloudFiles.allowOverwrites = false`, files are processed exactly once, tracked by path. With `allowOverwrites = true` it processes the latest version, and you must handle duplicates. Databricks recommends immutable files.

**In RetailPulse.** Replay overwrites `batch_000001.json` and so on each day, which is why the job needs a full refresh. Naming batches by run would let Auto Loader ingest them incrementally without overwrites.

### Q34. Directory listing, file notifications, or file events?

**Principle.** Directory listing scans the path. File notification mode subscribes to storage events. With Unity Catalog file events, Databricks keeps a file-events cache for the external location, and Auto Loader reads from it, which avoids repeated listing.

**In RetailPulse.** Volumes with a few hundred batch files are fine with listing. File events matter when a landing path holds millions of files.

### Q35. How does Auto Loader handle schema changes?

**Principle.** With a `schemaLocation`, it infers and stores the schema. New columns trigger the configured evolution mode: add them (default, by restarting the stream), rescue them, fail, or ignore. Mismatched values land in `_rescued_data`.

**In RetailPulse.** The code uses explicit schemas (`_BATCH`, `_PRODUCT_CHANGE`). That's a reasonable contract stance, but unknown fields are silently dropped. Auto Loader with a fixed schema and `rescue` mode would keep them.

### Q36. What is `_rescued_data`?

**Principle.** A column where Auto Loader puts data that doesn't match the schema, such as wrong types or unexpected fields, so nothing is lost and you can quarantine on it.

**In RetailPulse.** A non-null `_rescued_data` would be a natural fourth quarantine rule once bronze uses Auto Loader.

### Q37. How would you cap how much one update ingests?

**Principle.** Use `cloudFiles.maxFilesPerTrigger` or `cloudFiles.maxBytesPerTrigger` to bound each micro-batch.

**In RetailPulse.** Not needed for Olist's size. It matters for a backfill of a large landing path on a 2X-Small-sized budget.

### Q38. How do you capture the source file for lineage?

**Principle.** Select `_metadata.file_path` and `_metadata.file_modification_time` in the reading query.

**In RetailPulse.** Not captured today, so a quarantined event can't be traced to its batch file, though `batch_id` sits on the batch document and could be kept.

### Q39. Can Auto Loader read from a Unity Catalog volume?

**Principle.** Yes. Volumes are a governed path (`/Volumes/catalog/schema/volume/...`) and work as an Auto Loader source.

**In RetailPulse.** All seven landing locations are managed volumes, so switching to Auto Loader needs no new storage.

### Q40. How would you introduce Auto Loader here without breaking anything?

**Principle.** Add a layer, prove parity, then switch consumers.

**In RetailPulse.** (1) Replay writes uniquely named batches. (2) Add `bronze.order_event_batches` with Auto Loader and file metadata. (3) Point silver at bronze. (4) Compare one run's silver with the current output. (5) Remove `full_refresh: true` from the job.

### Q41. What does the Delta transaction log provide?

**Principle.** An ordered log of commits (`_delta_log`) that gives ACID transactions, snapshot isolation, time travel, and schema enforcement on object storage. Writers use optimistic concurrency.

**In RetailPulse.** Every published table is Delta, so silver and gold get atomic commits: a failed update leaves readers on the previous version.

### Q42. How does time travel help operations?

**Principle.** `VERSION AS OF` and `TIMESTAMP AS OF` let you query or restore earlier versions within retention. `RESTORE` rolls back a table.

**In RetailPulse.** Useful for comparing yesterday's gold with today's when a check fails. For pipeline-owned tables, fix the code and rerun rather than restoring by hand.

### Q43. What does `VACUUM` do, and what's the risk?

**Principle.** It deletes data files no longer referenced by recent versions, after a retention period (7 days by default). A shorter retention breaks time travel and concurrent readers.

**In RetailPulse.** Daily full refreshes rewrite whole tables, so old files pile up until vacuumed. On Unity Catalog managed tables, predictive optimization can run it automatically.

### Q44. Partitioning, Z-ordering, or liquid clustering?

**Principle.** Liquid clustering (`CLUSTER BY`) is the current recommendation for new tables: it adapts layout to query patterns without fixed partitions. Partition only very large tables on low-cardinality columns. Z-ordering is the older technique.

**In RetailPulse.** The tables are small, so none is needed. If `order_events_clean` grew, clustering by `order_id` and `event_time` would serve both the CDC lookups and time filters.

### Q45. What are deletion vectors?

**Principle.** They mark deleted or updated rows without rewriting the whole file, making `DELETE`, `UPDATE`, and `MERGE` cheaper. Files are rewritten later during optimization.

**In RetailPulse.** AUTO CDC targets receive updates, so deletion vectors would help an incremental `orders_current`. Today the full refresh rewrites everything anyway.

### Q46. What's Change Data Feed?

**Principle.** With `delta.enableChangeDataFeed = true`, a Delta table records row-level changes (`_change_type`, version, timestamp) that consumers can read incrementally.

**In RetailPulse.** Not used. CDF on `orders_current` would let a downstream system consume order status changes, but only once the table is updated incrementally instead of rebuilt.

### Q47. Schema enforcement or schema evolution?

**Principle.** Enforcement rejects writes that don't match the table schema. Evolution (for example `mergeSchema`) adds new columns deliberately. Pipelines manage evolution for their datasets.

**In RetailPulse.** The contract says adding a nullable column is compatible and anything else is breaking. Explicit read schemas enforce it at the source.

### Q48. When do you use `CHECK` constraints instead of expectations?

**Principle.** Delta `CHECK` and `NOT NULL` constraints reject the whole write when violated, for any writer. Expectations live in the pipeline and can warn, drop, or fail.

**In RetailPulse.** Expectations fit, because the pipeline is the only writer and drop-with-quarantine is the desired behaviour. `principal_scope` uses `NOT NULL` on `principal` and `role`.

### Q49. How do you handle small files?

**Principle.** Many small files slow reads. Use optimized writes, auto compaction, `OPTIMIZE`, or predictive optimization on managed tables.

**In RetailPulse.** Replay writes 1,000-event batches. At the 3.75 events per order seen in the synthetic replay, Olist's roughly 99,000 orders become a few hundred files. The published tables are small enough that this isn't a concern.

### Q50. What does predictive optimization do?

**Principle.** On Unity Catalog managed tables, Databricks decides when to run `OPTIMIZE`, `VACUUM`, and statistics collection.

**In RetailPulse.** All tables are managed. Whether Free Edition enables it wasn't checked.

### Q51. Why `DECIMAL` for money?

**Principle.** `DOUBLE` can't represent most decimal fractions exactly, so sums and averages pick up tiny errors that change rounded results.

**In RetailPulse.** The input schema reads `price` as `DOUBLE`. The average order value comes out as 343.45 instead of 343.46 on some days, which fails the job's revenue check. Reproduced locally on 6 of 594 days, and fixed by summing `CAST(price AS DECIMAL(18, 2))` (F1).

### Q52. How does Delta handle concurrent writers?

**Principle.** Optimistic concurrency: each writer commits a new version, and conflicts on the same files are detected and retried or failed. Row-level concurrency reduces conflicts.

**In RetailPulse.** Only the pipeline writes silver and gold. The checks task appends to `check_results`, with `max_concurrent_runs: 1`, so writes don't conflict.

### Q53. Managed or external tables?

**Principle.** Managed tables let Unity Catalog own storage and lifecycle, and get platform optimizations. External tables point at storage you manage, for sharing with other engines or strict location control.

**In RetailPulse.** All managed, because Free Edition doesn't support custom storage locations. Dropping a managed table removes its data, which is why F3 (destroy drops shared schemas) matters.

### Q54. What is `MERGE INTO`, and when is AUTO CDC better?

**Principle.** `MERGE` upserts with your own match logic. For CDC you must also deduplicate, compare sequences, and maintain SCD2 intervals by hand. AUTO CDC does that from keys, a sequence, and an SCD type.

**In RetailPulse.** AUTO CDC handles both silver targets in about 20 lines. The equivalent `MERGE` for out-of-order SCD Type 2 would need explicit interval splitting.

### Q55. How do you choose file formats for landing data?

**Principle.** Columnar formats are best for analytics. JSON and CSV are common for landing because producers emit them. Land in whatever arrives, then convert to Delta immediately.

**In RetailPulse.** The orders CSV and JSON batches land in volumes. Silver and gold are Delta. A bronze Delta layer would make the conversion point explicit.

### Q56. What are Lakeflow Jobs?

**Principle.** Databricks' orchestrator: a job is a graph of tasks (notebooks, Python scripts, wheels, SQL, dbt, pipelines, other jobs, loops, and conditions) with triggers, retries, parameters, and notifications.

**In RetailPulse.** `retailpulse_refresh` has three tasks: a Python replay, a pipeline task, and a Python checks task, chained with `depends_on`.

### Q57. How do task dependencies and conditions work?

**Principle.** `depends_on` orders tasks. By default a task runs only if all its dependencies succeed. `run_if` can change that, for example to run a clean-up even after a failure.

**In RetailPulse.** Default behaviour: if replay fails, the pipeline doesn't run, and if the pipeline fails, the checks don't run. A failed replay still leaves partial batches in the volume (F16).

### Q58. How does a job run a pipeline?

**Principle.** A `pipeline_task` triggers an update of a pipeline by id and waits for it. It can request a full refresh.

**In RetailPulse.** `pipeline_id: ${resources.pipelines.retailpulse_medallion.id}` with `full_refresh: true`. The bundle resolves the id at deploy time.

### Q59. What triggers can a job have?

**Principle.** Cron schedules, periodic intervals, file arrival, table updates, and continuous runs.

**In RetailPulse.** `periodic: { interval: 1, unit: DAYS }`. A file-arrival trigger on the `olist_orders` volume would run the job when a new CSV lands, instead of every day.

### Q60. How do you make jobs resilient?

**Principle.** Retries with limits for transient failures, timeouts, idempotent tasks, notifications, and repair runs that rerun only failed tasks.

**In RetailPulse.** Tasks are idempotent: replay clears and rewrites, the pipeline fully refreshes, and checks append a dated row. There are no retries, timeouts, or notifications (F10).

### Q61. What does `max_concurrent_runs: 1` protect?

**Principle.** It prevents overlapping runs that could interleave writes or double-process input.

**In RetailPulse.** Two runs at once would clear each other's batches mid-pipeline. The setting prevents that.

### Q62. What is a repair run?

**Principle.** It reruns only the failed tasks of a run and their dependants, reusing successful results.

**In RetailPulse.** If only `checks` fails, a repair reruns checks without replaying or refreshing. That's useful once the F1 fix is deployed.

### Q63. How do serverless job tasks get dependencies?

**Principle.** A job `environment` lists an environment version and pip dependencies. Tasks reference it by key.

**In RetailPulse.** `environment_key: retailpulse` with `environment_version: "2"` and `--editable ${workspace.file_path}`, so both Python tasks import the package.

### Q64. How do tasks pass parameters?

**Principle.** Through task parameters and job parameters, and for values computed at run time through task values.

**In RetailPulse.** Replay gets `--input` and `--output` paths. Checks get `--catalog` and `--items`. All come from bundle variables, so `dev` and `prod` differ only in configuration.

### Q65. Who does a job run as?

**Principle.** A job runs as its owner unless `run_as` names another user or service principal. Production jobs should run as a service principal.

**In RetailPulse.** No `run_as`, so it runs as the deploying user. Free Edition has no service principal, according to the repository.

### Q66. How do you make the check task fail the job but still record the result?

**Principle.** Write the evidence first, then exit non-zero.

**In RetailPulse.** `checks_task.py` appends to `governance.check_results`, then returns 1 if any check failed. The table keeps a history even of failed runs.

### Q67. What would you add to the job definition?

**Principle.** Make failures visible and bounded.

**In RetailPulse.** `email_notifications.on_failure`, `timeout_seconds`, one retry on replay, a file-arrival trigger, and a SQL task that applies the governance scripts.

### Q68. What are Declarative Automation Bundles?

**Principle.** Bundles (formerly Databricks Asset Bundles) describe Databricks resources, such as jobs, pipelines, schemas, volumes, dashboards, and Genie spaces, as YAML in a repository. The CLI validates, deploys, runs, and destroys them per target.

**In RetailPulse.** `databricks.yml` plus seven resource files deploy four schemas, seven volumes, one pipeline, one job, one Genie agent, and four dashboards.

### Q69. What do targets give you?

**Principle.** One definition, several deployments with different variables, modes, hosts, and permissions.

**In RetailPulse.** `dev` (default, development mode, personal schema, paused schedule) and `prod` (production mode, `retailpulse` schema, active schedule), both on the same Free Edition workspace.

### Q70. What does development mode do to deployed resources?

**Principle.** It prefixes resource names with the developer's name and pauses schedules and triggers, so personal copies don't collide or run on a timer.

**In RetailPulse.** The job and pipeline get the prefix and the trigger pauses. `presets.skip_name_prefix_for_schema: true` keeps schema names clean, but the layer schemas aren't separated at all (F3).

### Q71. How do bundle variables work?

**Principle.** Declare variables with defaults, override per target or with `--var`, and reference them as `${var.name}`. Built-ins such as `${workspace.current_user.short_name}` and `${resources.pipelines.x.id}` are resolved at deploy time.

**In RetailPulse.** `workspace_host`, `catalog`, `schema`, and `warehouse_id`. The job finds the pipeline through `${resources.pipelines.retailpulse_medallion.id}`.

### Q72. What is the direct deployment engine?

**Principle.** Bundles historically deployed through Terraform. The direct engine calls Databricks APIs itself, and newer resource types may depend on it.

**In RetailPulse.** `engine: direct`, with a comment that Genie spaces deploy only with the direct engine.

### Q73. How do you deploy bundles from CI?

**Principle.** Authenticate as a service principal, ideally with OAuth workload identity federation, validate, then deploy. Gate production behind an approval.

**In RetailPulse.** A personal access token from repository secrets, because the repository says Free Edition has no service principal. Every push to `main` deploys `prod` with no approval (F11).

### Q74. What does `bundle validate` catch, and what doesn't it?

**Principle.** It resolves variables and checks the configuration against the schema and the workspace. It doesn't run anything, so it can't catch SQL or data errors.

**In RetailPulse.** CI validates only before the prod deploy. Running it on pull requests would catch YAML mistakes earlier.

### Q75. What does `bundle destroy` remove?

**Principle.** Everything the bundle deployed for that target, including schemas, and therefore their managed tables.

**In RetailPulse.** The repository itself warns that destroying either target drops `silver`, `gold`, and `governance`, because both targets define them (F3).

### Q76. How do you keep files out of a bundle sync?

**Principle.** `sync.exclude` patterns keep documentation, tests, and other non-runtime files out of the workspace.

**In RetailPulse.** Excludes `.cursor`, `docs`, `tests`, and `site`.

### Q77. How do you run a bundle job from the command line?

**Principle.** `databricks bundle run <resource> --target <t>` starts the job and streams status.

**In RetailPulse.** `databricks bundle run retailpulse_refresh --target dev` is the first workspace test the project still needs.

### Q78. Can a bundle deploy a Genie space and dashboards?

**Principle.** Yes. The bundle resource reference lists `dashboards` and `genie_spaces`. Dashboards take a `.lvdash.json` file and can set a default catalog and schema.

**In RetailPulse.** Four dashboards with `dataset_catalog` and `dataset_schema: gold`, and a Genie agent with its full `serialized_space`.

### Q79. What is a SQL warehouse?

**Principle.** Compute for SQL: Databricks SQL, dashboards, Genie, and BI tools. Serverless warehouses start quickly and scale automatically.

**In RetailPulse.** The one 2X-Small warehouse Free Edition provides, used by Genie and the four dashboards. The bundle doesn't create it.

### Q80. What are AI/BI dashboards?

**Principle.** Databricks' native dashboards: datasets defined in SQL, visual widgets on them, a published version, and optionally Genie alongside.

**In RetailPulse.** Revenue, Delivery, Review Trends, and RFM Segmentation, each over one gold table, with the same ratio-of-sums formulas as Genie.

### Q81. How should a dashboard compute a rate across many rows?

**Principle.** Sum the numerator and the denominator, then divide. Never average pre-computed rates.

**In RetailPulse.** The delivery dashboard uses `SUM(on_time_orders) / SUM(delivered_orders)`, and reviews use `SUM(average_score * reviews) / SUM(reviews)`.

### Q82. What does ANSI mode change?

**Principle.** It makes Spark SQL follow the SQL standard more closely: overflows, invalid casts, and invalid timestamp parsing raise errors instead of returning null. Databricks documents it as on by default in Spark 4.0 and Databricks Runtime 17.0 and above.

**In RetailPulse.** Reproduced locally: with ANSI on, a malformed timestamp fails the quality SQL, and Olist-format dates fail two gold views. With it off, those dates silently produce a 0% on-time rate (F2).

### Q83. `to_timestamp` or `try_to_timestamp`?

**Principle.** `try_to_timestamp` returns null on bad input in any mode. Use it whenever bad input is expected and handled downstream.

**In RetailPulse.** Every timestamp in the rules and gold SQL uses `to_timestamp`. Switching keeps the quarantine path working under ANSI.

### Q84. How do you parameterise SQL safely?

**Principle.** Use named parameters or validate identifiers. Never format untrusted text into SQL.

**In RetailPulse.** `checks_sql.sql_for` accepts a catalog name only if it matches `^[A-Za-z0-9_]+$`, and a test covers it.

### Q85. How do you schedule a SQL alert?

**Principle.** A Databricks SQL alert runs a query on a schedule and notifies when a condition holds.

**In RetailPulse.** A good first alert: no passing `check_results` row in the last 26 hours.

### Q86. Where should KPI logic live: dashboard, Genie, or table?

**Principle.** In the table or a governed metric layer, so every consumer computes the same thing.

**In RetailPulse.** The gold views hold the base facts, and the ratio formulas are repeated in Genie measures and dashboard widgets. A shared metric definition would remove that repetition.

### Q87. When can a materialized view refresh incrementally?

**Principle.** Databricks documents incremental refresh only for serverless pipelines and supported sources such as Delta tables, materialized views, and streaming tables. Volumes aren't supported, and `SUM` or `AVG` over `FLOAT` or `DOUBLE` can force a full recompute, while `DECIMAL` allows incremental refresh.

**In RetailPulse.** Gold reads volume files and sums `DOUBLE`, so every refresh is a full recompute, and the job forces a full refresh anyway (F8).

### Q88. How do you check whether a materialized view can be incrementalised?

**Principle.** `EXPLAIN CREATE MATERIALIZED VIEW` reports whether the query qualifies.

**In RetailPulse.** Worth running on `daily_sales` once the inputs come from bronze Delta tables and prices are `DECIMAL`.

### Q89. What makes a Spark aggregation slow?

**Principle.** Shuffles of skewed keys, too many small files, wide rows, Python UDFs, and repeated scans.

**In RetailPulse.** None at this size. `customer_rfm` has three global `NTILE` windows with no partition, which put all rows in one partition, so it's the first view to watch at scale.

### Q90. Why are un-partitioned window functions a scaling risk?

**Principle.** `OVER (ORDER BY ...)` without `PARTITION BY` sends every row to one task.

**In RetailPulse.** RFM quintiles need a global order, so the fix isn't partitioning. Approximate quantiles (`percentile_approx`) as bucket edges would scale, at the cost of exact ties.

### Q91. How do you cut cost for a daily batch on serverless?

**Principle.** Process only what changed, keep jobs short, and avoid reprocessing history.

**In RetailPulse.** Unique batch names plus Auto Loader, no full refresh, and `DECIMAL` money so gold can refresh incrementally (F7, F8).

### Q92. When is caching worth it?

**Principle.** Disk and result caches speed repeated reads. Explicit `cache()` in pipelines is rarely needed and can mislead.

**In RetailPulse.** Not used. Dashboards and Genie benefit from the warehouse's caching without code.

### Q93. How do you size a SQL warehouse for Genie?

**Principle.** Genie generates many small queries. Concurrency matters more than size, and so does auto-stop.

**In RetailPulse.** Fixed at 2X-Small on Free Edition. Gold tables are small, so it's adequate.

### Q94. What would you measure first after deploying?

**Principle.** Task durations, rows per table, expectation results, and warehouse query time.

**In RetailPulse.** Replay time, pipeline update time per flow, and the quarantine share, to set baselines for the SLOs in OBSERVABILITY.md.

### Q95. What changes on a paid workspace?

**Principle.** More pipelines, service principals, account groups and SCIM, custom storage, classic compute, and Lakeflow Connect.

**In RetailPulse.** Separate catalogs or workspaces for `dev` and `prod`, a service principal running the job and deploys, account groups instead of `principal_scope`, and possibly Lakeflow Connect for a real source database.

### Q96. What's the single most important thing missing?

**Principle.** Evidence from the real platform.

**In RetailPulse.** One recorded workspace run (F4). Everything about AUTO CDC and governance is specified and tested in Python but not observed on Databricks.

### Q97. What surprised you when you reviewed the project?

**Principle.** Have a concrete, technical example ready.

**In RetailPulse.** The specification and the SQL disagreed by a cent. Floating-point averages rounded down where the specification rounded half-up, and the job's own check would have failed every day. Running the SQL locally against the Python found it in minutes.

### Q98. What would you do differently?

**Principle.** Show judgement, not regret.

**In RetailPulse.** Put a bronze layer with Auto Loader in from the start, write a SQL parity test alongside each specification function, and separate `dev` and `prod` schemas before the first deploy.

### Q99. How does this project show you can work on Databricks at scale?

**Principle.** Point to patterns, not size.

**In RetailPulse.** Declarative pipelines with expectations and quarantine, AUTO CDC with business-time sequencing, Unity Catalog row and column security, bundles with targets, and a job that checks its own output. Those patterns are the same at a petabyte. The data volume isn't, and I say so.

### Q100. How would you explain RetailPulse's status honestly?

**Principle.** Separate what ran, what's defined, and what's planned.

**In RetailPulse.** "The rules are tested in Python and the SQL was reproduced in local Spark. The pipeline, CDC, governance, Genie, and job are defined as a bundle but haven't run on a workspace. Auto Loader and bronze are next."

---

## 2. Data Engineering (Q101–Q150)

### Q101. How do you start designing a dataset?

**Principle.** State the grain in one sentence, then the key, the source, the refresh, and the quality rules. Columns come last.

**In RetailPulse.** The contract requires exactly that for every dataset: name, layer, kind, grain, key, source, refresh, expectations, and change policy. `gold.seller_delivery` is "one row per seller".

### Q102. Why is grain the most important decision?

**Principle.** Grain decides what can be summed, what can be joined, and what a duplicate means. Mixing grains silently double-counts.

**In RetailPulse.** Genie is told never to join gold tables, because each has a different grain: day, seller, person, review day, product-day.

### Q103. How do you turn a snapshot into events?

**Principle.** Emit only the transitions the snapshot can prove, give each a stable identity, and order them by business time.

**In RetailPulse.** `events_for_order` emits `created` always, `approved`, `shipped`, and `delivered` only when their timestamps exist, and the current status at the latest lower-ranked time. It never invents `invoiced` or `processing` for a delivered order.

### Q104. Why deterministic ids?

**Principle.** A replay or retry must produce the same keys, or downstream deduplication and joins break.

**In RetailPulse.** `event_id` is UUID5 of `order_id:status` in a fixed namespace. The same row always gives the same id, and a test checks it.

### Q105. Why UUID5 rather than a hash?

**Principle.** UUID5 is a standard, namespaced SHA-1 based identifier, so ids from different domains can't collide by accident, and it fits UUID-typed columns.

**In RetailPulse.** The namespace `6f9c2a4e-…` is part of the contract. Changing it would re-key every event.

### Q106. What does idempotent mean for a pipeline, and where is RetailPulse idempotent?

**Principle.** Running a step twice with the same input leaves the same output.

**In RetailPulse.** Replay rewrites the same file names, the pipeline fully refreshes, AUTO CDC ignores duplicate sequences, and checks append a timestamped row. The weak spot is replay's clear-then-write (F16).

### Q107. How do you make a file write safe against failure halfway?

**Principle.** Write to a temporary location, then publish atomically by rename or by a manifest. Never delete the old set before the new one is complete.

**In RetailPulse.** Replay deletes `batch_*.json` first, then writes. Writing to a run folder and switching a pointer would avoid a partial set (F16).

### Q108. How do you order events for replay?

**Principle.** Use a total order that's stable across runs: business time, then a meaningful tie-break, then an id.

**In RetailPulse.** `event_time`, then `status_rank`, then `order_id`. A test checks that input order doesn't change output.

### Q109. How do you handle missing values in CSV input?

**Principle.** Define the missing tokens explicitly and normalise them once at the edge.

**In RetailPulse.** Blank, `null`, `none`, and `nan` are missing. The reader opens the CSV with `utf-8-sig`, so a byte-order mark doesn't corrupt the first column name.

### Q110. How do you handle spelling variants in source data?

**Principle.** Normalise known variants at ingestion, record that you did, and reject unknown ones.

**In RetailPulse.** Replay maps `cancelled` to `canceled`. Silver quarantines `cancelled` if it arrives any other way. The checks count it as the known quirk `cancelled_spelling`.

### Q111. Quarantine or drop?

**Principle.** Drop only what you're sure is noise. Quarantine anything a person might need to explain, with the reason.

**In RetailPulse.** Every failed event goes to quarantine with `failed_rules`. Gold drops reviews outside 1 to 5 by rule, which is a business definition, not a quality failure.

### Q112. What makes a good quality rule?

**Principle.** It's named, documented, testable on one row, null-safe, and tied to a business reason.

**In RetailPulse.** `valid_order_id`, `known_status`, and `sensible_time` each have a Python predicate and SQL from the same constants, plus tests for each rule failing alone.

### Q113. How do you test a time window rule's boundary?

**Principle.** Test exactly at, just inside, and just outside each limit.

**In RetailPulse.** `test_rule_validation_time_window_boundary` covers the 180-day lag. The local reproduction added the purchase bounds `2016-01-01T00:00:00` (passes) and `2030-01-01T00:00:00` (fails).

### Q114. What's a data contract, practically?

**Principle.** A versioned, owned agreement about a dataset's grain, key, schema, semantics, and change rules, enforced in code.

**In RetailPulse.** `docs/data-contract.md` plus explicit read schemas and expectations. The gap is the five input files, whose formats aren't specified (F6).

### Q115. Which schema changes are breaking?

**Principle.** Renames, drops, type changes, and grain changes. Adding a nullable column usually isn't.

**In RetailPulse.** Exactly the repository's policy, with one stricter rule: any gold grain change is breaking even if only facts are added.

### Q116. How do you handle timestamps stored as strings?

**Principle.** Parse once at the boundary into a timestamp type with an explicit format and timezone, and quarantine failures.

**In RetailPulse.** Events keep string timestamps in a fixed format and parse them inside rules and gold SQL. That works for the replay format, but other formats either fail or vanish (F2).

### Q117. What went wrong with date formats, concretely?

**Principle.** Two implementations of one rule must accept the same inputs.

**In RetailPulse.** The Python specification reads the first 10 characters of any date. The SQL needs `YYYY-MM-DDTHH:MM:SS`. With Olist's `2017-10-18 00:00:00` the SQL either raises (ANSI on) or produces null dates, which made the on-time count 0 for every seller in the local reproduction.

### Q118. How do you choose types for money?

**Principle.** `DECIMAL` with a fixed scale, from ingestion to presentation, and explicit rounding rules.

**In RetailPulse.** Gold outputs `DECIMAL(18, 2)`, but the input schema reads `price` as `DOUBLE`, so intermediate sums aren't exact (F1).

### Q119. Why did the revenue check fail while revenue matched?

**Principle.** Rounding a sum hides small errors more often than rounding a quotient does.

**In RetailPulse.** Daily revenue matched to the cent. The average order value divides a slightly-off `DOUBLE` sum by the order count, and that crossed a half-cent boundary on 6 of 594 days.

### Q120. How do you reconcile a pipeline's output?

**Principle.** Compare counts and keys between layers, and recompute a key metric independently.

**In RetailPulse.** `reconciliation` compares distinct orders in clean with `orders_current`, and `revenue_validation` recomputes daily revenue in Python from the item files.

### Q121. What's a "known quirk", and why track it?

**Principle.** Source behaviour that looks wrong but is accepted. Counting it separates expected oddities from new defects.

**In RetailPulse.** Six quirks, such as missing approvals and the British spelling, are counted every run. Only an invented status fails the check.

### Q122. How would you backfill a year of data?

**Principle.** Make the pipeline idempotent, process in bounded chunks, verify each, then switch readers.

**In RetailPulse.** Today a backfill is just another full refresh over all files. With Auto Loader, `maxFilesPerTrigger` would bound each chunk.

### Q123. How do you deal with late-arriving data?

**Principle.** Order by business time, not arrival time, and make updates commutative where possible.

**In RetailPulse.** AUTO CDC sequences by `(event_time, status_rank)`, so a late `created` event can't replace a `delivered` one.

### Q124. What's your testing strategy for data pipelines?

**Principle.** Unit-test rules and transformations, integration-test the platform, and check data in production.

**In RetailPulse.** 54 unit tests, no integration tests yet, and a daily data check. The missing middle is running the SQL itself (F13).

### Q125. What is a parity test?

**Principle.** Two implementations of the same rule run on the same input, and the outputs must match.

**In RetailPulse.** I ran one locally: Python specification against the Spark SQL on 3,000 synthetic orders. Three of five views matched exactly, and the two that didn't revealed F1.

### Q126. How do you generate synthetic test data that's useful?

**Principle.** Match the real shape: key formats, distributions, edge cases, and deliberate bad values. Seed it for repeatability.

**In RetailPulse.** The reproduction used seed 42, 32-hex ids, realistic status mixes, missing approvals, multi-item orders, and out-of-range review scores.

### Q127. How do you define a KPI so it can't be misread?

**Principle.** Name the numerator, the denominator, what's excluded, and how it aggregates across rows.

**In RetailPulse.** "On-time rate: delivered orders delivered on or before the estimate, divided by delivered orders. Ratio of sums across sellers. One outcome per seller per order."

### Q128. Why one delivery outcome per seller per order?

**Principle.** Count at the grain of the decision. One order with three items from one seller is one delivery.

**In RetailPulse.** `seller_orders` groups by seller and order before counting, and a test covers it.

### Q129. How does RFM work, and what did you decide about ties?

**Principle.** Score recency, frequency, and monetary value into quantiles and map score combinations to segments. Ties need a deterministic rule.

**In RetailPulse.** `NTILE(5)` inverted so 5 is best, ties broken by `customer_unique_id`, and a first-match segment table. The local reproduction matched the Python exactly for 848 customers.

### Q130. Why `customer_unique_id` rather than `customer_id`?

**Principle.** Measure people, not accounts or orders.

**In RetailPulse.** In Olist, `customer_id` is per order. `customer_unique_id` is the person, so repeat customers only exist at that level.

### Q131. How do you anchor recency in a historical dataset?

**Principle.** Use the dataset's own latest date, not today's date, or every customer looks lapsed.

**In RetailPulse.** Recency is measured against the latest purchase date in the data.

### Q132. How do you organise a data repository?

**Principle.** Separate deployable definitions, shared code, job entry points, tests, and docs.

**In RetailPulse.** `resources/`, `src/retailpulse/`, `pipelines/`, `jobs/`, `tests/`, and `docs/`, with a rule of one entity per file.

### Q133. Python or SQL for transformations?

**Principle.** SQL for set logic that analysts should read. Python for orchestration, parsing, and code generation.

**In RetailPulse.** Gold is SQL held in Python strings. Rules generate their SQL from Python constants. Replay is pure Python.

### Q134. What are the risks of SQL stored in Python strings?

**Principle.** No syntax checking or linting until runtime, and easy drift from the specification.

**In RetailPulse.** That's how F1 survived: the test only checks that the SQL text mentions the right rules.

### Q135. How do you manage pipeline configuration across environments?

**Principle.** Variables per target, no environment logic in code.

**In RetailPulse.** Bundle variables flow into pipeline configuration and task parameters. The code never checks which target it's in.

### Q136. How do you size batches?

**Principle.** Big enough to avoid tiny files, small enough to retry cheaply.

**In RetailPulse.** 1,000 events per batch, configurable with `--batch-size`.

### Q137. How do you handle an empty input?

**Principle.** Decide explicitly: no-op, warning, or failure.

**In RetailPulse.** Replay writes no files for empty input, and the checks would still pass on empty tables. A volume floor check is missing (F10).

### Q138. How do you validate a job's inputs before running?

**Principle.** Check existence, schema, freshness, and volume, and fail fast.

**In RetailPulse.** Replay checks that the CSV exists and exits 1 if not. Nothing checks the five gold inputs.

### Q139. How do you handle personally identifiable data in pipelines?

**Principle.** Minimise it, tag it, restrict raw access, and mask it at serving time.

**In RetailPulse.** Customer geography is tagged and masked in `customer_geo`. Raw files sit in an owner-only volume. Events carry no names or addresses.

### Q140. What's your incident process for bad numbers in a dashboard?

**Principle.** Stop the spread, find the first layer where the numbers diverge, fix, backfill, and write it down.

**In RetailPulse.** Check `check_results`, compare gold with the Python specification, then silver counts, then the input files. A full refresh makes the backfill a rerun.

### Q141. How do you keep documentation honest?

**Principle.** Tie it to the code: generate what you can, review it in the same change, and test claims.

**In RetailPulse.** A test checks that `docs/delivery.md` lists every known quirk. Other docs have drifted, for example `architecture.md` still says no datasets are implemented (F18).

### Q142. How do you choose between a daily batch and streaming?

**Principle.** By the freshness the decision needs, not by fashion.

**In RetailPulse.** Store-day KPIs need daily freshness, so a triggered pipeline once a day fits.

### Q143. What does "exactly once" really mean in data pipelines?

**Principle.** Usually at-least-once delivery plus idempotent writes. The effect happens once, even if the work repeats.

**In RetailPulse.** Each run rebuilds from files, and AUTO CDC ignores duplicate sequences, so repeats don't duplicate rows.

### Q144. How do you handle dimension changes for reporting?

**Principle.** SCD Type 1 when only the current value matters, Type 2 when reports must reflect history at the time of the fact.

**In RetailPulse.** Orders are Type 1. Product category and weight are Type 2, so a future report can show the category a product had when it sold.

### Q145. What's the risk of a single global window in SQL?

**Principle.** It forces all data through one task.

**In RetailPulse.** RFM's `NTILE` windows have no partition. It's fine at 848 synthetic customers, and the first thing I'd change at millions.

### Q146. How do you make a data platform cheaper to run?

**Principle.** Incremental processing, fewer full scans, right-sized compute, and cleaning up old data.

**In RetailPulse.** Removing the daily full refresh is the biggest lever (F8).

### Q147. How do you review a colleague's pipeline change?

**Principle.** Check grain, keys, nulls, joins that change row counts, rounding, and tests that run the real query.

**In RetailPulse.** The two review comments I'd leave on the current code: sum money as `DECIMAL`, and use `try_to_timestamp`.

### Q148. What's the hardest data quality problem in this project?

**Principle.** Silent wrong answers are worse than failures.

**In RetailPulse.** F2 with ANSI off: delivery numbers become 0 without any error, and no check covers delivery.

### Q149. What would a senior engineer add next?

**Principle.** Evidence and guard rails, before features.

**In RetailPulse.** A workspace run with recorded results, a SQL parity test in CI, notifications, and contract formats for every input.

### Q150. Summarise your data engineering approach in this project.

**Principle.** Make rules explicit, test them, check outputs independently, and say what hasn't been proven.

**In RetailPulse.** Specification in Python, SQL in the pipeline, a daily independent check, and a list of 19 findings from my own review.

---

## 3. CDC (Q151–Q200)

### Q151. What is change data capture?

**Principle.** Capturing inserts, updates, and deletes from a source as a stream of changes, so targets can be kept in sync without full reloads.

**In RetailPulse.** The source is a snapshot, so replay manufactures the change stream: one event per proven status change, applied with AUTO CDC.

### Q152. Log-based, trigger-based, or query-based CDC?

**Principle.** Log-based reads the database's transaction log, with low overhead and complete history. Trigger-based writes changes to shadow tables. Query-based polls by timestamp or version and misses deletes and intermediate states.

**In RetailPulse.** None of these. It derives history from timestamp columns in a snapshot, which is closest to query-based, but it recovers intermediate statuses from the timestamps that recorded them.

### Q153. What does AUTO CDC do?

**Principle.** Given a source of change events, keys, and a sequence, it upserts into a target, handles out-of-order events, optionally applies deletes and truncates, and stores the result as SCD Type 1 or Type 2. Databricks positions it as the replacement for hand-written `MERGE` in CDC.

**In RetailPulse.** `dp.create_auto_cdc_flow` builds `orders_current` (Type 1) and `products_history` (Type 2).

### Q154. What was `apply_changes`?

**Principle.** The earlier name of the same API. Databricks documents that `create_auto_cdc_flow` replaces `apply_changes()` with the same signature.

**In RetailPulse.** The code uses the new name.

### Q155. Why must the target be created first?

**Principle.** AUTO CDC applies changes into a declared streaming table. `create_streaming_table` declares it, optionally with a schema.

**In RetailPulse.** Both flows call `dp.create_streaming_table(name=..., comment=...)` first.

### Q156. What are keys in AUTO CDC?

**Principle.** The columns that identify which target row an event applies to.

**In RetailPulse.** `order_id` for orders, `product_id` for products.

### Q157. What is `sequence_by` for?

**Principle.** It defines the logical order of events, so the runtime can apply them correctly even when they arrive out of order.

**In RetailPulse.** `struct(event_time, status_rank)` for orders, and `struct(event_time, change_rank)` for products.

### Q158. Why a struct in `sequence_by`?

**Principle.** A struct orders by its first field, then the next on a tie, which Databricks documents. It's the clean way to add a tie-breaker.

**In RetailPulse.** Two statuses often share a timestamp. An invoiced order's `invoiced` event takes the approval time, so `status_rank` decides that `invoiced` (3) wins over `approved` (2).

### Q159. Can the sequence be a string?

**Principle.** It must be a sortable type. A string sorts lexicographically, which only equals time order if the format is fixed-width and consistent.

**In RetailPulse.** `event_time` is a `YYYY-MM-DDTHH:MM:SS` string, and the `sensible_time` rule guarantees that shape before events reach the flow. Product changes have no such rule.

### Q160. What happens with null sequence values?

**Principle.** Avoid them. Filter or quarantine events with a null sequence before the flow, because ordering them is undefined from your point of view.

**In RetailPulse.** Impossible for orders, because `sensible_time` rejects nulls. Not guarded for product changes.

### Q161. How does AUTO CDC handle an older event that arrives after a newer one?

**Principle.** For Type 1, the older event doesn't overwrite the newer state. For Type 2, it's inserted into history at its sequence position.

**In RetailPulse.** Specified and tested in `cdc.py`: a late `created` doesn't replace `delivered`, and a late `books` change is inserted before `audio` without moving the open version.

### Q162. What happens when the same event arrives twice?

**Principle.** With the same key and sequence and values, the target is unchanged.

**In RetailPulse.** `test_cdc_scd_type1_same_sequence_is_idempotent`. Replays of the same batch can't duplicate a current order.

### Q163. SCD Type 1 versus Type 2?

**Principle.** Type 1 overwrites, so it keeps only the current value. Type 2 adds a new row per change with validity markers, keeping history.

**In RetailPulse.** Orders need only the current status, so Type 1. Product attributes need history for as-sold reporting, so Type 2.

### Q164. What other SCD types are there?

**Principle.** Type 0 never changes, Type 3 keeps a previous-value column, Type 4 uses a separate history table, and Type 6 combines 1, 2, and 3.

**In RetailPulse.** Type 2 plus a current view covers most needs. A Type 3 "previous category" column would suit a merchandising report.

### Q165. What are `__START_AT` and `__END_AT`?

**Principle.** The validity markers of an SCD Type 2 version: the sequence where it starts and where the next version starts. A null end means current.

**In RetailPulse.** Documented as the product version key with `product_id`. Databricks documents that they have the same data type as `sequence_by`, so here they're structs (F19).

### Q166. How do you write a point-in-time join against SCD Type 2?

**Principle.** Join on the key and on `start <= event_time < end`, treating a null end as open.

**In RetailPulse.** Compare `__START_AT.event_time` and `__END_AT.event_time` with the order's purchase time, because the markers are structs. AUTO_CDC.md has the query.

### Q167. What does `track_history_column_list` do?

**Principle.** It limits which columns create a new Type 2 version. Changes to other columns update the current version in place.

**In RetailPulse.** `category_name` and `weight_g` only. A test shows that an unchanged change doesn't open a version.

### Q168. How do you handle deletes?

**Principle.** `apply_as_deletes` with a condition such as `operation = 'DELETE'` marks events as deletes. In Type 2, the history is closed rather than erased.

**In RetailPulse.** Not modelled. Olist orders aren't deleted, and products have no delete events.

### Q169. Why does AUTO CDC keep tombstones after a delete?

**Principle.** So a late update with an older sequence can't resurrect a deleted row. Tombstones are kept for a configurable time (`pipelines.cdc.tombstoneGCThresholdInSeconds`).

**In RetailPulse.** Would matter once deletes are added, with retention set longer than the latest expected late arrival.

### Q170. What does `apply_as_truncates` do?

**Principle.** It truncates the whole target on a matching event. Databricks documents it as SCD Type 1 only and for specific cases.

**In RetailPulse.** Not used, and shouldn't be. Truncating `orders_current` because of one event would be dangerous.

### Q171. What does `ignore_null_updates` change?

**Principle.** By default a null in an update overwrites the target value. With `ignore_null_updates`, nulls keep the existing value, which supports partial updates.

**In RetailPulse.** Not needed, because every event carries every field.

### Q172. How do you choose which columns land in the target?

**Principle.** `column_list` or `except_column_list` select columns, for example to drop an operation code.

**In RetailPulse.** All event fields land, including `event_id` and `source`, which shows which event produced the current state.

### Q173. Why must the AUTO CDC source be a streaming source?

**Principle.** Changes are applied incrementally. Databricks documents that a read that encounters a change or deletion to an existing source record throws an error, so append-only sources are recommended.

**In RetailPulse.** `silver.order_events_clean` is an append-only streaming table, and `product_changes` is a file stream.

### Q174. What if the source table has updates?

**Principle.** Either read a change feed of the table, or use an option such as `skipChangeCommits` so the stream ignores rewrites, knowing it then misses those changes.

**In RetailPulse.** Not an issue: the full refresh rebuilds the source too.

### Q175. What does a full refresh do to an AUTO CDC target?

**Principle.** It clears the target and reprocesses the whole available source, so history is only as complete as the source.

**In RetailPulse.** Happens daily. `products_history` can be rebuilt only while every change file is still in the volume (F8).

### Q176. What is AUTO CDC FROM SNAPSHOT?

**Principle.** A variant that takes successive full snapshots of a source and derives the changes between them.

**In RetailPulse.** It would fit daily Olist exports, but it only sees differences between snapshots. Replay recovers statuses that happened between exports from their timestamps, which a snapshot diff can't.

### Q177. How would you test AUTO CDC behaviour without a workspace?

**Principle.** Specify the expected semantics in plain code and test scenarios against it, then confirm the same scenarios on the platform.

**In RetailPulse.** `cdc.py` and 8 tests do the first half. The second half, running those scenarios through the pipeline, is still open (F4).

### Q178. What's the subtle difference to verify between your specification and AUTO CDC?

**Principle.** Behaviour on exact ties.

**In RetailPulse.** The specification lets a later arrival with an equal full sequence replace the earlier one. Whether AUTO CDC does the same for differing values is unverified.

### Q179. How do you monitor CDC in production?

**Principle.** Track events applied, events ignored as older, late-arrival lag, deletes, and target row counts.

**In RetailPulse.** None yet. A useful first metric: events in clean versus rows in `orders_current`, which the reconciliation check already compares.

### Q180. How do you backfill a CDC target?

**Principle.** Replay the change history in sequence order into a fresh target, or run a one-time flow (`once=True`) for historical data and a normal flow for new data.

**In RetailPulse.** The full refresh is effectively a daily backfill.

### Q181. How do you handle a schema change in a CDC source?

**Principle.** Add the column to the source, decide whether it's tracked in Type 2, and check how existing rows treat the new column.

**In RetailPulse.** Adding a tracked product attribute changes when versions open, so it's a contract change plus a full refresh.

### Q182. What if two sources update the same key?

**Principle.** Unify them into one ordered stream with a common sequence, or give each its own target and reconcile.

**In RetailPulse.** One source per target, so this doesn't arise.

### Q183. How would Debezium-style events map to AUTO CDC?

**Principle.** Use the `op` field for `apply_as_deletes`, the payload's key for `keys`, and the log position or commit timestamp for `sequence_by`.

**In RetailPulse.** The event contract would gain an `operation` field if deletes were ever needed.

### Q184. Why not Lakeflow Connect for CDC here?

**Principle.** Managed connectors capture changes from databases and SaaS apps directly.

**In RetailPulse.** Databricks documents that Free Edition doesn't support database connectors that use CDC, because their ingestion gateway runs on classic compute. There's no source database anyway.

### Q185. What is Change Data Feed, and how is it different?

**Principle.** CDF records changes that happen to a Delta table. CDC usually refers to capturing changes from an upstream source. CDF lets a Delta table be a CDC source for the next system.

**In RetailPulse.** Enabling CDF on `orders_current` would publish order status changes downstream, but only with incremental updates.

### Q186. How do you make CDC idempotent end to end?

**Principle.** Deterministic event ids, deterministic sequences, and an apply step that ignores duplicates.

**In RetailPulse.** UUID5 ids, business-time sequences, and AUTO CDC's sequence handling.

### Q187. What's a bitemporal model?

**Principle.** It tracks when something was true in the business (valid time) and when the system recorded it (transaction time). Databricks documents a bitemporal option for AUTO CDC that needs a system sequence.

**In RetailPulse.** Only business time is modelled. Ingest time would come from bronze, which doesn't exist yet.

### Q188. How do you explain the replay engine's status rules?

**Principle.** Only emit what the data proves.

**In RetailPulse.** Statuses with their own timestamp are emitted when present. The current status is emitted at the latest earlier time. Nothing else is invented, and a check fails if a delivered order gains `invoiced` or `processing`.

### Q189. Why is the estimated delivery date not an event?

**Principle.** A promise isn't a state change.

**In RetailPulse.** `order_estimated_delivery_date` is ignored by replay and belongs in `delivery_promises` for the on-time comparison.

### Q190. What happens when an order's current status has a lower rank than an earlier one?

**Principle.** Sequence by time first, so the latest event wins regardless of rank.

**In RetailPulse.** Rank only breaks ties at the same timestamp.

### Q191. How would you add deletes for products safely?

**Principle.** Add an operation column, use `apply_as_deletes`, and keep tombstones long enough for late events.

**In RetailPulse.** `apply_as_deletes=expr("operation = 'DELETE'")` and a contract update for `product_changes`.

### Q192. How do you detect late events?

**Principle.** Compare business time with arrival or ingest time.

**In RetailPulse.** Not possible today, because there's no ingest time. Bronze with Auto Loader would add it.

### Q193. What's the risk of sequencing by ingest time instead of business time?

**Principle.** A delayed message would overwrite newer state.

**In RetailPulse.** That's exactly what sequencing by `event_time` prevents.

### Q194. How do you validate an SCD Type 2 table?

**Principle.** Check one open version per key, no overlapping intervals, no gaps, and that each version differs from the previous one in tracked columns.

**In RetailPulse.** The specification guarantees these. A SQL check on the real table would make it evidence.

### Q195. What SQL would check for overlaps?

**Principle.** Self-join versions of the same key where one starts before the other ends.

**In RetailPulse.** `SELECT product_id FROM silver.products_history a JOIN silver.products_history b USING (product_id) WHERE a.__START_AT < b.__START_AT AND (a.__END_AT IS NULL OR a.__END_AT > b.__START_AT)`.

### Q196. How would you show the CDC works to an interviewer?

**Principle.** A small worked example with out-of-order arrivals and the resulting table.

**In RetailPulse.** The products example: `audio` June, then `books` January, then `video` March, giving three ordered versions with audio still open.

### Q197. What's missing for SCD Type 2 to be real here?

**Principle.** A real source of changes.

**In RetailPulse.** Nothing produces product change files, so `products_history` has no input (F6). I'd say it demonstrates the pattern.

### Q198. How would CDC change if the pipeline ran incrementally?

**Principle.** State persists, so late events merge into existing history instead of a rebuild.

**In RetailPulse.** Removing `full_refresh` makes AUTO CDC carry state across runs, which is the mode it's designed for.

### Q199. What's your CDC checklist for a new source?

**Principle.** Keys, sequence, ties, nulls, deletes, late data, retention, schema changes, and how to backfill.

**In RetailPulse.** Keys and sequence are done carefully. Deletes, retention, and late-data monitoring are the open items.

### Q200. Summarise the CDC design in one breath.

**Principle.** Be precise and short.

**In RetailPulse.** "Replay turns snapshots into proven status events, AUTO CDC applies them by business time with a rank tie-break, Type 1 for orders and Type 2 for product attributes, specified and tested in Python, not yet run on a workspace."

---

## 4. Lakehouse (Q201–Q250)

### Q201. Lake, warehouse, or lakehouse?

**Principle.** A lake stores raw files cheaply but lacks transactions and governance. A warehouse gives fast governed SQL on proprietary storage. A lakehouse adds transactions, schemas, and governance to open formats on object storage, so one copy serves engineering, BI, and AI.

**In RetailPulse.** Files land in volumes, become Delta tables, and serve Genie and dashboards from the same storage, under one Unity Catalog.

### Q202. What does the medallion architecture mean to you?

**Principle.** Layers of increasing trust: bronze is what arrived, silver is cleaned and conformed with keys, gold is shaped for consumption. It's a convention, not a rule.

**In RetailPulse.** Silver is the first typed contract, and gold is the executive grain. Bronze is documented but empty (F7).

### Q203. What belongs in bronze?

**Principle.** Data as received, plus ingest metadata, with minimal parsing. Never drop source columns. Keep it replayable.

**In RetailPulse.** The contract says bronze adds `_ingest_timestamp` and `_source_file` and keeps the payload. Nothing implements it yet.

### Q204. What's the cost of skipping bronze?

**Principle.** You lose the raw history inside the lakehouse, file-level lineage, and the ability to reprocess when files are gone.

**In RetailPulse.** Silver reads volume files directly. If a batch file is overwritten or deleted, its events are gone, and a quarantined event can't be traced to its file.

### Q205. What belongs in silver?

**Principle.** Typed, validated, deduplicated, keyed entities and events: the reusable enterprise layer.

**In RetailPulse.** Clean and quarantined events, current orders, and product history.

### Q206. What belongs in gold?

**Principle.** Consumption-ready tables at a stated grain: aggregates, KPIs, and dimensional models.

**In RetailPulse.** Five KPI views and `customer_geo`, each with a one-sentence grain.

### Q207. Is gold a star schema here?

**Principle.** Gold can be dimensional (facts and dimensions) or purpose-built aggregates. Choose by consumer.

**In RetailPulse.** Purpose-built aggregates, one per executive question, because Genie answers better on narrow tables with one grain each. A dimensional model would suit open-ended analysis.

### Q208. Why one schema per layer?

**Principle.** Clear ownership and grants per layer, and simple discovery.

**In RetailPulse.** `silver`, `gold`, and `governance` schemas. Silver has no grants for consumers. The catch: those schemas are shared by both bundle targets (F3).

### Q209. How do you separate environments in a lakehouse?

**Principle.** Separate catalogs or workspaces for dev, test, and prod where possible. Otherwise separate schemas, never shared ones.

**In RetailPulse.** Free Edition has one workspace and the bundle can't create catalogs, so schemas are the only option. Today only the target default schema is separated.

### Q210. Why materialized views for gold?

**Principle.** They keep aggregates consistent with their sources without hand-written incremental logic.

**In RetailPulse.** Six gold views recompute from silver and the input files each run.

### Q211. What does "open format" buy you?

**Principle.** No lock-in to one engine. Other tools can read the same data, and storage outlives any compute choice.

**In RetailPulse.** All tables are Delta on managed storage. Delta Sharing or Iceberg reads would let another engine consume gold.

### Q212. Delta or Iceberg?

**Principle.** Both are open table formats with ACID and time travel. Databricks supports both in Unity Catalog. Pick by ecosystem and interoperability needs.

**In RetailPulse.** Delta, the default for pipeline datasets.

### Q213. How should a landing zone be designed?

**Principle.** Append-only, immutable files with unique names, partitioned by arrival date, with retention rules.

**In RetailPulse.** The event volume is overwritten daily with fixed names, which forces the full refresh. Unique, run-named files would fix that.

### Q214. How long do you keep raw files?

**Principle.** As long as you might need to rebuild, subject to cost and privacy rules.

**In RetailPulse.** Forever by default, because silver and gold are rebuilt from them daily. That makes the volumes the real system of record.

### Q215. How do you keep consumers stable while the pipeline changes?

**Principle.** Contracts on gold, views as a stable interface, and versioned breaking changes.

**In RetailPulse.** The contract treats any gold grain change as breaking. Genie and the dashboards depend on gold names and columns only.

### Q216. What's a semantic layer, and does RetailPulse have one?

**Principle.** A governed set of business definitions (measures, dimensions, joins) that tools share.

**In RetailPulse.** Partly: Genie measures and dashboard expressions repeat the same formulas. A shared metric definition would make it one layer.

### Q217. How do you serve BI and AI from the same data?

**Principle.** One governed copy, with access policies enforced in the catalog, not in each tool.

**In RetailPulse.** Genie and dashboards read the same gold views under the same grants. The row filter and mask apply to any tool that reads `customer_geo`.

### Q218. How do lakehouse tables give consistent reads during an update?

**Principle.** Readers see the last committed table version, because commits are atomic in the transaction log.

**In RetailPulse.** A dashboard during a refresh sees yesterday's gold until today's commit lands.

### Q219. What does a full refresh mean for readers?

**Principle.** Each table swaps to its new version on commit. Tables commit separately, so for a short time some may be new and others old.

**In RetailPulse.** Gold views are recomputed in one update, so the window is short, but a Genie question spanning two tables in that window could mix versions.

### Q220. How do you design for reprocessing?

**Principle.** Keep raw inputs, make transformations deterministic, and make writes idempotent.

**In RetailPulse.** All three hold: inputs in volumes, deterministic replay and SQL, and full-refresh writes.

### Q221. How does lineage help in a lakehouse?

**Principle.** It answers "what feeds this number?" and "what breaks if I change this?".

**In RetailPulse.** Unity Catalog can trace silver to gold to dashboards. Lineage starts at volume paths, not tables, because there's no bronze.

### Q222. Where should business rules live?

**Principle.** As close to the data as possible, and once.

**In RetailPulse.** Rules live in silver expectations and gold SQL, with a Python specification. The cost of having them twice is drift, which is how F1 happened.

### Q223. How do you handle reference data?

**Principle.** As slowly changing dimensions in silver, with the history policy decided per attribute.

**In RetailPulse.** Product attributes are Type 2. Customers are a plain input to gold.

### Q224. What's a data product in this project?

**Principle.** A dataset with an owner, a contract, quality checks, documentation, and consumers.

**In RetailPulse.** Each gold view qualifies: an owner by layer, a contract row, a KPI specification, a daily check (for revenue), and Genie and dashboard consumers.

### Q225. How do you handle data that arrives in different formats over time?

**Principle.** Normalise at bronze, version the contract, and quarantine anything unexpected.

**In RetailPulse.** The silver rules quarantine bad timestamps for events. Gold inputs have no such guard (F2, F6).

### Q226. How would you add the planned retail subject areas?

**Principle.** One vertical slice at a time, contract first.

**In RetailPulse.** The repository's plan: stores first (small, referenced by everything), `bronze_stores` then `silver_stores` with a key expectation, gold untouched until transactions exist.

### Q227. How do you test a lakehouse end to end?

**Principle.** A small, representative fixture, run through the real pipeline in a dev environment, with assertions on every layer.

**In RetailPulse.** The integration tests folder is empty. The plan: a fixture in the dev volumes, the job run, and assertions on `check_results`.

### Q228. How do you think about freshness?

**Principle.** Agree a target per consumer, measure it, and alert when it's missed.

**In RetailPulse.** Daily. No measurement yet. The latest passing `check_results` row is the natural freshness signal.

### Q229. Batch views or streaming tables for KPIs?

**Principle.** KPIs that change when old data changes need recomputation, so materialized views. Append-only logs suit streaming tables.

**In RetailPulse.** KPIs are materialized views. Events are streaming tables.

### Q230. How do you keep a lakehouse cheap?

**Principle.** Incremental processing, compaction, retention, and compute that stops when idle.

**In RetailPulse.** Serverless and triggered, but no incremental processing yet (F8).

### Q231. How would you share gold with a partner?

**Principle.** Delta Sharing shares tables read-only across platforms without copying.

**In RetailPulse.** National aggregates could be shared. Never `customer_geo`.

### Q232. What happens to data if the pipeline is deleted?

**Principle.** Tables published by a pipeline are managed by it, and deleting the pipeline can remove them. Know the lifecycle before deleting anything.

**In RetailPulse.** Data is rebuildable from volumes, but `principal_scope` isn't, and `bundle destroy` drops its schema (F3).

### Q233. How do you recover from a bad deployment?

**Principle.** Redeploy the previous version and rebuild from raw.

**In RetailPulse.** Redeploy the previous commit, and the next full refresh rebuilds everything. Back up `principal_scope` first.

### Q234. What are the trade-offs of a single pipeline?

**Principle.** Simpler orchestration and consistent snapshots, but one failure blocks everything and all layers share a cadence.

**In RetailPulse.** A gold failure fails the update even if silver succeeded. Acceptable at this size, and forced by Free Edition.

### Q235. How do you handle a downstream consumer that needs intraday data?

**Principle.** Increase pipeline frequency or add a continuous path for the hot dataset only.

**In RetailPulse.** The repository says intraday freshness would still use the same triggered pipeline, run more often.

### Q236. How do you document a lakehouse?

**Principle.** Contracts per dataset, an architecture overview, runbooks, and an honest status.

**In RetailPulse.** Nine design docs in the repository plus this documentation set, with evidence tags on every claim.

### Q237. What's the role of volumes in a lakehouse?

**Principle.** Governed storage for files that aren't tables: landing data, models, documents.

**In RetailPulse.** Seven managed volumes hold every input, governed by Unity Catalog grants.

### Q238. How would you migrate from this design to Auto Loader and bronze without downtime?

**Principle.** Build the new path alongside, compare outputs, then switch.

**In RetailPulse.** Add bronze, point a copy of silver at it in dev, compare with the current silver, then switch and drop the full refresh.

### Q239. How do you avoid "gold sprawl"?

**Principle.** Every gold table needs an owner, a consumer, and a contract row. Delete ones nobody uses.

**In RetailPulse.** Six gold views, each tied to a KPI or the governance policy.

### Q240. Why keep `product_price_history` separate from `products_history`?

**Principle.** Don't mix observed behaviour with reference attributes.

**In RetailPulse.** One is the average price charged per day, the other the category and weight history. Genie is told which is which.

### Q241. How do you decide what's PII in a lakehouse?

**Principle.** Classify columns, tag them, and apply policies by tag or table.

**In RetailPulse.** Four columns tagged `pii`, and a filter and mask on the one geographic table.

### Q242. How do you handle a source that changes history?

**Principle.** Treat corrections as new events with their own sequence, or rebuild from corrected snapshots.

**In RetailPulse.** A corrected orders CSV is replayed in full, and the daily full refresh rebuilds everything.

### Q243. What's the system of record here?

**Principle.** The authoritative source for a fact.

**In RetailPulse.** The landed files. The repository says gold rows are aggregates, not a system of record.

### Q244. How would you scale this to 100 million orders?

**Principle.** Incremental ingestion, clustering, partition-aware windows, and decimal sums.

**In RetailPulse.** Auto Loader bronze, no full refresh, liquid clustering on events, approximate quantiles for RFM, and incremental gold.

### Q245. What would break first at that scale?

**Principle.** The step that reprocesses everything or funnels data through one task.

**In RetailPulse.** The daily full refresh first, then RFM's single-partition windows.

### Q246. How do you think about data contracts between layers?

**Principle.** Each layer promises its consumers a grain, key, schema, and quality. Breaking changes are versioned.

**In RetailPulse.** Explicit contracts for silver and gold. The input layer is the gap (F6).

### Q247. How do you handle unknown reference values?

**Principle.** Keep the fact, flag the unknown, and let gold decide.

**In RetailPulse.** The contract says silver records referential mismatches and keeps them, so gold can decide. Inner joins in gold drop items without a current order today.

### Q248. Why are inner joins a lakehouse risk in gold?

**Principle.** They silently drop facts with missing dimensions.

**In RetailPulse.** `daily_sales` inner-joins items to `orders_current`. An item whose order was quarantined disappears from revenue, which the revenue check can't see, because it uses the same join.

### Q249. What's your lakehouse design philosophy, in one line?

**Principle.** Raw kept, rules explicit, consumption simple, governance central.

**In RetailPulse.** It follows all four, except "raw kept" inside the lakehouse, which waits for bronze.

### Q250. How does RetailPulse compare with a production lakehouse?

**Principle.** Be specific about the gap.

**In RetailPulse.** Same patterns: medallion, CDC, contracts, governance, semantic access. Missing: bronze, incremental processing, environment isolation, monitoring, and a recorded run.

---

## 5. Unity Catalog (Q251–Q275)

### Q251. What is Unity Catalog?

**Principle.** Databricks' governance layer for data and AI: one metastore of catalogs, schemas, tables, views, volumes, functions, and models, with grants, lineage, tags, audit, and fine-grained policies across workspaces.

**In RetailPulse.** Four schemas, seven volumes, pipeline tables, two policy functions, three views, tags, and grants to three groups.

### Q252. Explain the three-level namespace.

**Principle.** `catalog.schema.object`. Catalogs usually separate environments or domains. Schemas group related objects.

**In RetailPulse.** `{catalog}.silver.orders_current`, `{catalog}.gold.daily_sales`, `{catalog}.governance.principal_scope`, with the catalog as a bundle variable.

### Q253. Which privileges does a user need to query a table?

**Principle.** `USE CATALOG` on the catalog, `USE SCHEMA` on the schema, and `SELECT` on the table.

**In RetailPulse.** The access script grants `USE SCHEMA` and `SELECT`. `USE CATALOG` is a manual step noted in the script.

### Q254. Managed or external volumes?

**Principle.** Managed volumes live in Unity Catalog's managed storage and are deleted with the volume. External volumes point at a governed external location.

**In RetailPulse.** Seven managed volumes, because Free Edition has no custom storage locations.

### Q255. How do you grant access to files in a volume?

**Principle.** `READ VOLUME` and `WRITE VOLUME`, plus `USE` on the catalog and schema.

**In RetailPulse.** None are granted, which is right: `gold.customers` holds unmasked geography.

### Q256. Who owns pipeline-published tables?

**Principle.** The pipeline manages them, and its owner is their owner. Ownership decides who can grant and alter.

**In RetailPulse.** The deploying user owns the pipeline and therefore silver and gold. The governance objects are owned by whoever runs the SQL scripts.

### Q257. How do grants survive a pipeline full refresh?

**Principle.** A full refresh reprocesses data in the same object, so grants on the object are expected to stay. Verify it on your runtime.

**In RetailPulse.** Expected, not verified. It's one of the first things to check after a workspace run (F12).

### Q258. What are Unity Catalog tags?

**Principle.** Key-value metadata on catalogs, schemas, tables, and columns, used for discovery, classification, and tag-based policies.

**In RetailPulse.** `pii = zip_prefix` and `pii = identifier` on four columns, applied with `ALTER TABLE ... ALTER COLUMN ... SET TAGS`.

### Q259. Tags or table properties?

**Principle.** Tags are governed metadata Unity Catalog understands. Table properties are free-form key-values stored with the table.

**In RetailPulse.** Both. The pipeline sets `retailpulse.pii.*` properties as a fallback, and the access script sets real tags.

### Q260. What are row filters and column masks?

**Principle.** SQL functions attached to a table. A row filter returns a boolean per row. A column mask returns the value to show. Both apply to every query, from every tool.

**In RetailPulse.** `allow_customer_state` filters `customer_geo` by state, and `mask_zip_prefix` masks the ZIP prefix by role and state.

### Q261. Whose rights does a filter function run with?

**Principle.** Databricks documents that filters run with the definer's rights, except functions that check user context, such as `IS_ACCOUNT_GROUP_MEMBER`, which run as the invoker.

**In RetailPulse.** Membership checks run as the person querying. The lookup in `principal_scope` happens inside the function.

### Q262. Why can a mask take extra columns?

**Principle.** `MASK fn USING COLUMNS (...)` passes other columns of the same row, so the mask can depend on row context.

**In RetailPulse.** The ZIP mask receives `customer_state`, so a regional manager sees clear prefixes only in assigned states.

### Q263. Are restricted views still needed if you have filters?

**Principle.** Views give role-specific interfaces and simpler grants. Filters and masks still apply underneath.

**In RetailPulse.** Three views over `customer_geo`, each granted to the matching role. The mask still runs as the invoker.

### Q264. How does Unity Catalog lineage work here?

**Principle.** Unity Catalog records which tables and columns feed which, from the queries it runs.

**In RetailPulse.** Silver to gold to dashboards and Genie queries. Lineage starts at volume paths, because there's no bronze table.

### Q265. How do you audit access?

**Principle.** Audit logs record who accessed what. System tables expose audit and lineage where they're available.

**In RetailPulse.** Not configured. On Free Edition, check which system tables are exposed before promising an audit report.

### Q266. How do you separate environments in Unity Catalog?

**Principle.** Separate catalogs per environment, bound to workspaces, with distinct grants.

**In RetailPulse.** One catalog and shared layer schemas, so `dev` and `prod` aren't separated (F3). Target-specific schema names are the Free Edition fix.

### Q267. Can a bundle create a catalog?

**Principle.** Bundles can manage catalogs where the deploying identity has the privilege.

**In RetailPulse.** The repository says the bundle doesn't create catalogs on Free Edition, so the catalog is an input variable.

### Q268. What's the difference between `is_account_group_member` and `is_member`?

**Principle.** `is_account_group_member` checks account-level groups. `is_member` checks workspace-local groups. Unity Catalog grants use account groups.

**In RetailPulse.** The functions use `is_account_group_member`. Whether groups created in a Free Edition workspace count is unverified, which is why `principal_scope` exists as a fallback (F12).

### Q269. How do functions get permission to read `principal_scope`?

**Principle.** Databricks documents that filters run with the definer's rights, and its own mapping-table example relies on the function reading a table the caller can't. Confirm on your workspace rather than assume.

**In RetailPulse.** Only `retail_admin` gets `SELECT` on `principal_scope`. The design expects the filter to work for analysts and managers through the function. That's one of the access tests to run (F12).

### Q270. Why grant `EXECUTE` on the policy functions?

**Principle.** `EXECUTE` lets a principal call a function directly. Whether it's needed for the filter to apply depends on the platform's rules, so check before granting broadly.

**In RetailPulse.** The script grants it to all three roles. It's harmless here, because the functions reveal only the caller's own role, but I'd verify whether it's required.

### Q271. How do you change a row filter safely?

**Principle.** `CREATE OR REPLACE FUNCTION` changes behaviour immediately for all queries. Test with each role first.

**In RetailPulse.** The functions script uses `CREATE OR REPLACE`. A per-role access test after each change is the guard.

### Q272. What's attribute-based access control?

**Principle.** Policies applied by tags or attributes rather than per table, so new tables inherit protection.

**In RetailPulse.** Policies are per table today. With ABAC, the `pii` tags could drive masks on every tagged column.

### Q273. How do you discover data in Unity Catalog?

**Principle.** Comments, tags, and search in Catalog Explorer.

**In RetailPulse.** Every schema, table, and volume has a comment written in the bundle or pipeline, describing its grain or contents.

### Q274. What would you check first on a real workspace?

**Principle.** That the policy does what the specification says, for each role.

**In RetailPulse.** Four users, one query each against `customer_geo`, plus whether tags and grants survive the next full refresh.

### Q275. What's the Unity Catalog lesson from this project?

**Principle.** Governance objects need a lifecycle as careful as data.

**In RetailPulse.** `principal_scope` sits in a schema the bundle can destroy. Policy data needs its own backup and environment.

---

## 6. Governance (Q276–Q300)

### Q276. What's your governance goal for customer geography?

**Principle.** Least privilege: each role sees only what it needs, and anyone unknown sees nothing.

**In RetailPulse.** Admins see everything clearly, analysts see all states with a partial ZIP, managers see assigned states clearly, and anyone else sees no rows.

### Q277. What does "deny by default" mean in practice?

**Principle.** Access exists only where it's explicitly granted. A missing role means no access.

**In RetailPulse.** Grants name three groups and never `account users`. The functions return false or `*****` for anyone else. A test covers an unknown principal.

### Q278. Why mask the ZIP prefix instead of dropping it?

**Principle.** Keep analytic value while reducing identifiability.

**In RetailPulse.** Two characters keep the region for analysts. Clear values stay with admins and assigned managers.

### Q279. How are regional assignments stored?

**Principle.** In a governed mapping table, keyed by identity.

**In RetailPulse.** `governance.principal_scope (principal, role, allowed_state)`, matched on `current_user()`. A manager without a state is denied.

### Q280. Why a mapping table instead of groups per state?

**Principle.** Groups per state multiply quickly. A table scales and is easy to audit.

**In RetailPulse.** One table for state assignments. It also carries roles, because group checks may not work on Free Edition.

### Q281. What's the risk of a mapping table?

**Principle.** Whoever can write it can grant access.

**In RetailPulse.** Only the owner can write. I'd also log changes and review them.

### Q282. Why is `customer_rfm` not granted to managers?

**Principle.** A filter needs a column to filter on.

**In RetailPulse.** RFM has a person id but no state, so it can't be limited to a region. Managers don't get it at all.

### Q283. How do you classify data?

**Principle.** By sensitivity and type, recorded as tags, with policies tied to them.

**In RetailPulse.** `pii` with values `zip_prefix` and `identifier`.

### Q284. How do you keep raw sensitive files safe?

**Principle.** No grants on raw storage, and keep it out of schemas that get broad grants.

**In RetailPulse.** `gold.customers` is owner-only. Moving it to a landing schema would prevent accidents.

### Q285. How do you test a governance policy?

**Principle.** A specification with tests, plus an access test on the platform for each role.

**In RetailPulse.** Ten specification tests (Run). The platform test is the open part (F12).

### Q286. How do you handle null states?

**Principle.** Decide explicitly, then test it.

**In RetailPulse.** Null-state rows stay visible to admins and analysts, and are hidden from managers. A test covers it.

### Q287. How do you handle short ZIP prefixes?

**Principle.** Make sure masking never reveals the whole value.

**In RetailPulse.** A prefix of two characters or fewer becomes all asterisks for analysts. A test covers it.

### Q288. Who approves access changes?

**Principle.** A data owner, with changes tracked in version control or a ticket.

**In RetailPulse.** Grants live in `governance.access.sql`, so changes go through review. `principal_scope` rows don't, which is a gap.

### Q289. How do you govern AI access to data?

**Principle.** The AI reads data with the asking user's permissions, and sensitive tables stay out of its scope.

**In RetailPulse.** Genie's data sources exclude `customer_geo`, and users need `SELECT` on each table it uses.

### Q290. What's the governance risk in CI/CD?

**Principle.** Deploy credentials can change anything, so they need the strongest protection.

**In RetailPulse.** A personal token deploys production on every push to `main`. I'd add an approval gate and pin the CLI action (F11).

### Q291. How do you handle offboarding?

**Principle.** Remove access in every place it's granted.

**In RetailPulse.** Remove the user from the group and delete their `principal_scope` rows. Both grant access.

### Q292. What's the governance risk of shared schemas?

**Principle.** Environments that share objects share accidents.

**In RetailPulse.** Destroying `dev` drops production's `principal_scope`, and with it every regional assignment (F3).

### Q293. Why is the deployer a permanent admin?

**Principle.** Bootstrap rows should be temporary or tied to a non-human identity.

**In RetailPulse.** The functions script inserts the current user as `retail_admin`, which the repository says keeps every row during refresh. The deployer then always sees all customer data.

### Q294. How do you document a governance policy?

**Principle.** A role matrix, the functions' rules, the apply order, and the tests.

**In RetailPulse.** `docs/governance.md` has all four, and this set adds the assumptions still to verify.

### Q295. How would you extend governance to new tables?

**Principle.** Tag first, then apply policies by tag.

**In RetailPulse.** Tag new person-level columns `pii` and attach the same mask pattern, or move to tag-based policies.

### Q296. How do you prove compliance to an auditor?

**Principle.** Show the policy, the tests, the grants, and access logs.

**In RetailPulse.** Policy and tests exist. Grants exist as SQL. Logs need a workspace.

### Q297. How do you stop people bypassing a view?

**Principle.** Don't grant the base table, or protect the base table itself.

**In RetailPulse.** The base table carries the filter and mask, so even direct access is protected. That's stronger than view-only security.

### Q298. What governance would a regulator ask about first?

**Principle.** Who can see personal data, and how you know.

**In RetailPulse.** Admins see clear ZIP prefixes and person ids. Analysts see person ids and partial ZIPs. The evidence today is tests, not access logs.

### Q299. What's your governance weak point?

**Principle.** Name it.

**In RetailPulse.** Unverified identity assumptions on Free Edition and shared schemas across targets (F3, F12).

### Q300. Summarise RetailPulse governance in one breath.

**Principle.** Short and exact.

**In RetailPulse.** "One table with a state row filter and a ZIP mask, three roles plus a mapping table, deny by default, PII tagged, specified and tested in Python, not yet applied to a workspace."

---

## 7. Genie (Q301–Q325)

### Q301. What is a Genie agent?

**Principle.** A Databricks feature that answers natural-language questions by generating SQL over Unity Catalog tables, grounded by the author's instructions, example SQL, and metadata. Databricks documents that Genie agents were formerly called Genie spaces.

**In RetailPulse.** The `retailpulse` Genie agent over five gold views, defined in `resources/retailpulse.genie.yml`.

### Q302. Chat mode or Agent mode?

**Principle.** Chat mode answers with one query and its results. Agent mode (formerly Research Agent) breaks a complex question into several queries and returns a report with citations. It's slower.

**In RetailPulse.** Configured and designed for Chat mode only. Agent mode fits "why" questions later, once Chat-mode accuracy is measured.

### Q303. How do you ground Genie in business definitions?

**Principle.** Table and column descriptions, synonyms, instructions, reusable SQL snippets (measures, filters, expressions), and trusted example SQL.

**In RetailPulse.** All five: 5 table descriptions, synonyms on 9 columns, 7 instruction lines, 5 measures, 1 filter, 1 expression, and 5 trusted examples.

### Q304. Why tell Genie not to join gold tables?

**Principle.** Joining tables of different grains duplicates rows and inflates sums.

**In RetailPulse.** Day, seller, person, review day, and product-day grains. The instruction is "Query each gold table on its own. Do not join them."

### Q305. How do you stop Genie averaging rates?

**Principle.** Define the measure as a ratio of sums and state the rule in instructions.

**In RetailPulse.** The `on_time_rate` measure is `SUM(on_time_orders) / SUM(delivered_orders)`, and the instruction says "Do not average the seller rates".

### Q306. What are synonyms for?

**Principle.** They map users' words to columns, so "AOV" or "OTD" finds the right field.

**In RetailPulse.** `aov`, `average basket`, `otd`, `on time delivery`, `rating`, `customer satisfaction`, `returning customer`, and others.

### Q307. What's the difference between a measure and an example SQL?

**Principle.** A measure is a reusable aggregate expression that Genie can combine with any question. An example SQL is a full trusted answer to one question.

**In RetailPulse.** Five measures (revenue, on-time rate, late share, repeat rate, review score) and five matching full examples.

### Q308. How do Genie benchmarks work?

**Principle.** You store questions with SQL answers and run them as fresh queries. Databricks scores a Chat-mode answer Good when its SQL or results match the SQL answer, Bad when it's empty, errors, has extra columns, or gives a different single value, and otherwise needs manual review.

**In RetailPulse.** Five benchmarks are defined. None has been run.

### Q309. What's wrong with RetailPulse's benchmarks?

**Principle.** A benchmark should test what users will ask, not what the agent was shown.

**In RetailPulse.** Each of the five is word for word a trusted example with the same SQL, one phrasing each. Databricks recommends two to four phrasings per question (F9).

### Q310. What would a good benchmark set contain?

**Principle.** Paraphrases, time windows, traps, segments, ambiguity, out-of-scope questions, and role-based checks.

**In RetailPulse.** About 40 questions across those groups. GENIE_AGENT.md lists examples, such as "Average on-time rate across sellers", which must still use a ratio of sums.

### Q311. How do you evaluate an Agent-mode answer?

**Principle.** Databricks documents that an LLM judge grades Agent-mode benchmarks against optional evaluation notes.

**In RetailPulse.** Not configured. I'd write evaluation notes such as "must use the review-weighted mean".

### Q312. How does Genie respect access control?

**Principle.** It queries Unity Catalog, so the user needs `SELECT` on each table, and row filters and masks apply.

**In RetailPulse.** A regional manager's RFM question fails, because that role has no grant on `customer_rfm`. `customer_geo` isn't a data source at all.

### Q313. Can instructions replace access control?

**Principle.** No. Instructions guide the model. Grants enforce access.

**In RetailPulse.** "Do not join" is advice. The real protections are grants and the filter and mask.

### Q314. How do you keep Genie consistent with dashboards?

**Principle.** Use the same definitions in both, ideally from one source.

**In RetailPulse.** Dashboards and Genie measures use the same formulas. They're written twice, so a metric view or shared definition would be safer.

### Q315. What's the subtle error in the review score measure?

**Principle.** Weighting rounded averages adds rounding error.

**In RetailPulse.** `average_score` is rounded to two decimals per day before weighting. The exact mean is available from the `score_1` to `score_5` counts (F17).

### Q316. How do you handle "monthly" questions?

**Principle.** Provide a trusted expression or a monthly table, so the agent doesn't invent date logic.

**In RetailPulse.** The `sale_month` expression is `DATE_TRUNC('MONTH', daily_sales.sale_date)`.

### Q317. How do you handle questions Genie can't answer?

**Principle.** Genie can ask a clarifying question. Out-of-scope data simply isn't available to it.

**In RetailPulse.** No ZIP or state data is in scope, so "which ZIP codes buy most?" can't be answered from the data.

### Q318. What does Genie need to run?

**Principle.** A SQL warehouse and Unity Catalog tables the user can read.

**In RetailPulse.** `warehouse_id` is still the placeholder `0000000000000000`, so the agent can't be deployed until it's set.

### Q319. How do you deploy a Genie agent as code?

**Principle.** As a bundle resource, so its configuration is versioned and reviewed.

**In RetailPulse.** `resources.genie_spaces.retailpulse` with a full `serialized_space`, set up for the direct engine. It hasn't been deployed yet.

### Q320. How do you improve Genie over time?

**Principle.** Review failed questions, add trusted examples and instructions for the patterns, and re-run benchmarks after every change.

**In RetailPulse.** The process is ready, but there's no usage yet. The first step is a scored benchmark run.

### Q321. What's a sample question for?

**Principle.** It shows users what the agent can answer well.

**In RetailPulse.** Four sample questions. "Which RFM segment has the most customers?" has no trusted SQL, so I'd add one.

### Q322. How would you measure Genie's business value?

**Principle.** Adoption, the share of answers accepted without edits, the benchmark Good rate, and questions that moved off ad-hoc analyst requests.

**In RetailPulse.** None measured yet. The benchmark Good rate is the first metric.

### Q323. What's the risk of letting Genie read person-level data?

**Principle.** Users can list individuals in ways a dashboard never would.

**In RetailPulse.** Analysts can ask for lists of `customer_unique_id` from `customer_rfm`. That's within their grant, but segment counts alone would be safer for Genie.

### Q324. How do you keep Genie fast and cheap?

**Principle.** Small, well-described gold tables, trusted SQL for common questions, and a warehouse with auto-stop.

**In RetailPulse.** Gold tables are small aggregates. Free Edition's 2X-Small warehouse is shared by Genie and the dashboards.

### Q325. How would you describe the Genie work honestly?

**Principle.** What's configured, what's measured, what's next.

**In RetailPulse.** "The agent is defined with descriptions, synonyms, five measures, and trusted SQL that matches the dashboards. It hasn't been deployed, the benchmarks repeat the examples, and a real benchmark set is the next step."

---

## Quick reference

| Fact | Value |
| --- | --- |
| Platform | Databricks Free Edition, serverless only |
| Pipeline | `retailpulse_medallion`, triggered, `channel: CURRENT` |
| Schemas | `{target schema}`, `silver`, `gold`, `governance` |
| Volumes | 7 managed |
| Silver | `order_events_clean`, `order_events_quarantine`, `orders_current` (SCD1), `products_history` (SCD2) |
| Gold | `daily_sales`, `seller_delivery`, `customer_rfm`, `review_trend`, `product_price_history`, `customer_geo` |
| Rules | `valid_order_id`, `known_status`, `sensible_time` (window 180 days, purchase in 2016–2029) |
| Sequence | Orders `(event_time, status_rank)`. Products `(event_time, change_rank)` |
| Event id | UUID5 of `order_id:status`, namespace `6f9c2a4e-1b7d-4e8a-9c3f-5d2b8a7e4c10` |
| Job | replay → pipeline (full refresh) → checks, daily, `max_concurrent_runs: 1` |
| Checks | `reconciliation`, `revenue_validation`, `known_quirks` (6 quirks) |
| Roles | `retail_admin`, `analyst`, `regional_manager` |
| Genie | 5 tables, 5 measures, 5 trusted examples, 5 benchmarks |
| Tests | 54 unit tests, all pass (Run). `ruff`: 12 findings |
| Local reproduction | 3,000 orders, 11,254 events. AOV off by 0.01 on 6 of 594 days. Fixed with `DECIMAL` |
| Findings | 19: 4 high, 8 medium, 7 low |

## Answers to avoid

| Don't say | Say instead |
| --- | --- |
| "I used Auto Loader" | "I read the replay batches with a typed file stream. Auto Loader and a bronze layer are the next step" |
| "It runs daily on Databricks" | "It's defined as a bundle with a daily job. It hasn't run on a workspace yet" |
| "AUTO CDC handles late data correctly" | "I specified the expected behaviour in Python and tested it. The pipeline uses the same keys and sequence" |
| "The KPIs are validated" | "The job validates revenue daily, and my local Spark run showed it would fail on cent rounding until money is summed as DECIMAL" |
| "Genie is 100% accurate on benchmarks" | "The benchmarks haven't been run, and they repeat the trusted examples, so I'd expand them first" |
| "Dev and prod are isolated" | "They're separate targets, but they share the layer schemas. That's the first thing I'd fix" |
| "Production-grade governance" | "A row filter, mask, tags, and deny-by-default grants, specified and tested in Python, not yet applied" |
