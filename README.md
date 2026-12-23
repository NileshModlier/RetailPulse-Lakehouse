# RetailPulse Lakehouse

Databricks lakehouse for multi-store retail operations. The platform target is Databricks Free Edition: Python, SQL, Unity Catalog, and Lakeflow pipelines deployed with a Declarative Automation Bundle.

**Status: M5 delivery.** `retailpulse_refresh` replays orders, refreshes the pipeline, and checks revenue, reconciliation, and known quirks. GitHub Actions runs the tests and deploys the prod bundle when a workspace token is set. Bronze dataset folders are still placeholders.

## Architecture

Landing files flow through one serverless pipeline into a Unity Catalog schema. A daily job runs that pipeline. Development deploys pause the schedule.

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

Design notes:

- [Architecture](docs/architecture.md)
- [Medallion design](docs/medallion-design.md)
- [Data contract](docs/data-contract.md)
- [Business context](docs/business-context.md)
- [Replay engine](docs/replay-engine.md)
- [Silver layer](docs/silver-layer.md)
- [Gold layer](docs/gold-layer.md)
- [Governance](docs/governance.md)
- [Delivery](docs/delivery.md)
- [Case study site](site/README.md)

## Repository

```text
.
├── databricks.yml
├── pyproject.toml
├── resources
│   ├── retailpulse.schema.yml
│   ├── retailpulse.pipeline.yml
│   └── retailpulse_refresh.job.yml
├── src/retailpulse              # events.py, replay_events.py
├── pipelines/retailpulse        # Lakeflow datasets
│   ├── bronze
│   ├── silver
│   ├── gold
│   └── explorations             # gitignored notebooks
├── jobs                         # future task source
├── tests
│   ├── unit
│   └── integration
└── docs
```

| Location | Holds |
| --- | --- |
| `resources` | Bundle definitions for the schema, pipeline, and job |
| `pipelines/retailpulse/{bronze,silver,gold}` | Python and SQL dataset files, one entity per file |
| `src/retailpulse` | Olist replay engine (`events.py`, `replay_events.py`) |
| `jobs` | Notebooks or scripts for tasks other than the pipeline refresh |
| `tests/unit` | Pytest for `src/retailpulse`, no warehouse required |

Bronze, silver, and gold share the `retailpulse_medallion` pipeline. Free Edition allows one active pipeline per pipeline type.

## Prerequisites

- Databricks CLI 0.283.0 or newer
- A Free Edition workspace with an existing Unity Catalog catalog
- Python 3.12 and [uv](https://docs.astral.sh/uv/) for local tests and the pipeline stub

```bash
databricks -v
databricks auth login --host https://dbc-xxxxxxxx-xxxx.cloud.databricks.com
```

Accept the `DEFAULT` profile name when the CLI prompts for one.

## Configure

Set the workspace URL. Change the catalog if the workspace catalog is not `main`.

```bash
databricks bundle validate --target dev --var="workspace_host=https://dbc-xxxxxxxx-xxxx.cloud.databricks.com"
```

You can also edit the `workspace_host` default in `databricks.yml`. Replace `warehouse_id` with the Free Edition SQL warehouse before deploying Genie and the dashboards.

| Target | Schema | Schedule |
| --- | --- | --- |
| `dev` (default) | `{short_name}_retailpulse` | Paused |
| `prod` | `retailpulse` | Daily refresh is active |

`prod` and `dev` deploy to the same Free Edition workspace. Use `prod` only when the daily refresh should run.

## Deploy

From the repository root:

```bash
databricks bundle validate --target dev
databricks bundle deploy --target dev
```

GitHub Actions runs the same tests on pull requests and on `main`. A push to `main` deploys `--target prod` when `DATABRICKS_HOST` and `DATABRICKS_TOKEN` are set. The token is a workspace personal access token. Free Edition has no service principal.

Apply `resources/governance.functions.sql` in the RetailPulse catalog before the first pipeline update that publishes `gold.customer_geo`. Apply `resources/governance.access.sql` after that table exists. Silver, gold, and governance objects appear after those steps. `silver`, `gold`, and `governance` are shared by both targets, so destroy drops them:

```bash
databricks bundle destroy --target dev
```

## Replay Olist orders

The engine reads an orders CSV and writes JSON batches. Contract, status ranks, and the rules for a missing approval time are in [docs/replay-engine.md](docs/replay-engine.md).

```bash
python -m retailpulse.replay_events --input path/to/olist_orders_dataset.csv --output batches
```

## Local checks

```bash
uv sync
uv run pytest
uv run ruff check .
```

## Platform limits baked into this repo

- Serverless compute only. The pipeline sets `serverless: true` and defines no cluster.
- One triggered pipeline. The refresh job is replay, then that pipeline, then the checks.
- No catalog creation, no custom storage location, and no Lakeflow Connect CDC ingestion.
- Python and SQL only.

Details and the deployment diagram are in [docs/architecture.md](docs/architecture.md).
