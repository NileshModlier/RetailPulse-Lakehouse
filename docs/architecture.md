# Architecture

RetailPulse is a single-workspace lakehouse on Databricks Free Edition. Declarative Automation Bundles deploy a Unity Catalog schema, one serverless Lakeflow pipeline, and one Lakeflow Job. Python and SQL define datasets. The pipeline publishes streaming tables and materialized views into Unity Catalog.

No datasets are implemented yet. Each of `bronze`, `silver`, and `gold` contains `_layer.py`, which declares no tables, so the pipeline library globs resolve during validation.

## Runtime flow

```mermaid
flowchart TB
  files[Landing files in a Unity Catalog volume]
  job[Lakeflow Job retailpulse_refresh]
  bronze[Bronze streaming tables]
  silver[Silver streaming tables]
  gold[Gold materialized views]
  uc[Unity Catalog schema]

  job -->|pipeline update| bronze
  files -->|read by the pipeline| bronze
  bronze --> silver
  silver --> gold
  gold -->|publish| uc
```

The job triggers the pipeline. The pipeline owns the graph from bronze through gold. Callers query the published schema with a SQL warehouse or serverless notebook compute.

## Deployment

```mermaid
flowchart LR
  repo[This repository] --> cli[Databricks CLI bundle deploy]
  cli --> dev[dev target]
  cli --> prod[prod target]
  dev --> ws[Free Edition workspace]
  prod --> ws
```

| Target | Mode | Schema | Schedule |
| --- | --- | --- | --- |
| `dev` | `development` | `{user}_retailpulse` | Paused |
| `prod` | `production` | `retailpulse` | Daily, active |

Both targets use the same workspace host. Free Edition provides one workspace and one metastore. `dev` prefixes deployed job and pipeline names and pauses triggers. The schema name is not prefixed (`skip_name_prefix_for_schema`), because a development prefix is not a valid schema strategy here. The personal schema isolates dev tables from `retailpulse`.

The catalog is an input (`var.catalog`, default `main`). The bundle creates the schema. It does not create the catalog.

## Unity Catalog layout

```text
{catalog}
├── {user}_retailpulse          # dev target default schema
├── retailpulse                 # prod target default schema
├── silver                      # M2 quality and CDC tables
│   ├── order_events_clean
│   ├── order_events_quarantine
│   ├── orders_current
│   ├── products_history
│   └── volumes order_events, product_changes
├── gold                        # M3 executive tables
│   ├── daily_sales
│   ├── seller_delivery
│   ├── customer_rfm
│   ├── review_trend
│   ├── product_price_history
│   ├── customer_geo
│   └── volumes order_items, order_reviews, customers, delivery_promises
└── governance                  # M4 masks, row filters, and restricted views
    ├── principal_scope
    ├── allow_customer_state
    ├── mask_zip_prefix
    ├── customers_admin
    ├── customers_analyst
    └── customers_regional
```

`silver`, `gold`, and `governance` are shared by the dev and prod targets so those names stay stable on this one workspace. Destroying either target drops those schemas. Planned subject-area tables remain in `docs/data-contract.md`. Contracts are in `docs/silver-layer.md`, `docs/gold-layer.md`, and `docs/governance.md`.

## Repository roles

| Path | Role |
| --- | --- |
| `databricks.yml` | Bundle name, variables, dev and prod targets |
| `resources/*.yml` | Schema, pipeline, and refresh job |
| `src/retailpulse` | Importable Python helpers |
| `pipelines/retailpulse` | Lakeflow dataset source |
| `jobs` | Replay and check tasks for `retailpulse_refresh` |
| `tests` | Local unit tests and later deployed checks |
| `docs` | Architecture, medallion rules, and the data contract |

Pipeline `root_path` is the repository root. The pipeline environment installs this project as an editable package so dataset code can `import retailpulse`.

## Compute and platform limits

Free Edition constraints that this repository is built around:

| Limit | How the bundle responds |
| --- | --- |
| Serverless compute only | `serverless: true`, no cluster block |
| One active Lakeflow pipeline per pipeline type | One triggered pipeline |
| Five concurrent job tasks | `retailpulse_refresh` runs replay, the pipeline, then checks, one at a time |
| One 2X-Small SQL warehouse | Queries are ad hoc; the bundle does not create a warehouse |
| No custom workspace storage locations | No `storage_root` on the schema |
| No Lakeflow Connect CDC connectors | File landing in a volume is the ingestion path |
| No R or Scala | Python and SQL only |
| No account console or account API | Catalog must already exist |
| One workspace and one metastore | `dev` and `prod` are targets, not workspaces |

Quotas can suspend compute for the rest of the day. Data already written to Unity Catalog remains.

## Authentication

The CLI profile is `DEFAULT`. Set `workspace_host` to the Free Edition workspace URL before deploy. OAuth user-to-machine login is the expected setup on Free Edition. Service principals and account-level SCIM are unavailable.

## What a refresh run does

1. Land `olist_orders_dataset.csv` in the `olist_orders` volume.
2. `retailpulse_refresh` replays that file into `order_events`.
3. The same run full-refreshes `retailpulse_medallion`.
4. Silver applies the quality rules and AUTO CDC. Gold rebuilds the contracted grains.
5. The check task reconciles orders, validates revenue, and records known quirks in `governance.check_results`.
6. Consumers read `{catalog}.gold.*` and `{catalog}.silver.*`.
