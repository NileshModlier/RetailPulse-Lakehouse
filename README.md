# RetailPulse Lakehouse

**A Databricks lakehouse that turns the public Olist e-commerce orders into a replayable event stream, applies quality rules and AUTO CDC in silver, publishes executive KPIs in gold, and protects customer geography with Unity Catalog row filters and column masks**

> **Evidence boundary.** Written on 29 November 2026 from `RetailPulse_Lakehouse.zip` (repository status "M5 delivery"). The bundle, pipeline, job, Genie agent, dashboards, governance SQL, and deploy workflow are **defined**. The repository holds **no evidence of a run on a Databricks workspace**: the workspace host and warehouse id are placeholders, and there are no run logs, event-log extracts, or check results. Two things ran here: the 54 unit tests, which all pass, and a local PySpark 4.0.1 reproduction of the pipeline SQL against synthetic data. **Auto Loader isn't used.** The repository leaves it out on purpose. The **bronze layer is empty**.

---

## Evidence tags used in every document

| Tag | Meaning |
| --- | --- |
| **Run** | Executed here on 29 November 2026 (unit tests, lint) |
| **Reproduced** | Executed here in local PySpark 4.0.1 with synthetic data. It isn't Databricks, so the results show what the SQL does, not what a workspace did |
| **Specified** | A Python function in `src/retailpulse` that the repository treats as the business rule, covered by unit tests |
| **Defined** | Bundle YAML, pipeline code, SQL, or workflow that has never run on a workspace as far as the repository shows |
| **Not built** | Planned in the repository's docs, or absent |

## What it is

```mermaid
flowchart LR
  CSV[olist_orders_dataset.csv<br/>in a UC volume] --> R[replay task<br/>Python]
  R -->|JSON batches| EV[(volume<br/>silver/order_events)]
  EV --> C[silver.order_events_clean<br/>3 expectations]
  EV --> Q[silver.order_events_quarantine<br/>failed_rules]
  C -->|AUTO CDC SCD1| OC[silver.orders_current]
  PC[(volume<br/>silver/product_changes)] -->|AUTO CDC SCD2| PH[silver.products_history]
  GV[(volumes<br/>gold/items, reviews,<br/>customers, promises)] --> G
  OC --> G[gold materialized views<br/>5 KPIs + customer_geo]
  G --> GE[Genie agent]
  G --> DB[4 AI/BI dashboards]
  G --> CK[checks task<br/>governance.check_results]
```

| Piece | Technology | Status |
| --- | --- | --- |
| Replay engine | Python: one Olist order row becomes its status events (UUID5 ids) | **Specified**, 8 tests |
| Silver quality | Lakeflow pipeline: three expectations and a quarantine table | **Defined**, rules **Specified** |
| Current orders | AUTO CDC, SCD Type 1, sequenced by `(event_time, status_rank)` | **Defined**, behaviour **Specified** |
| Product history | AUTO CDC, SCD Type 2 on `category_name` and `weight_g` | **Defined**, behaviour **Specified**, no input data in the project |
| Gold KPIs | Five materialized views: revenue, delivery, RFM, reviews, price | **Defined**, rules **Specified**, SQL **Reproduced** |
| Governance | Row filter, column mask, three restricted views, `pii` tags, grants to three groups | **Defined**, policy **Specified** |
| Genie agent | Instructions, synonyms, 5 measures, 5 trusted SQL examples, 5 benchmarks | **Defined** |
| Dashboards | Revenue, Delivery, Review Trends, RFM Segmentation | **Defined** |
| Orchestration | Lakeflow Job: replay, pipeline full refresh, checks, daily | **Defined** |
| CI/CD | GitHub Actions: pytest on PRs, bundle deploy to `prod` from `main` | **Defined** |
| Auto Loader and bronze | Not used. Silver reads the landing JSON with a plain streaming read | **Not built** |

## Evidence

| Check | Result | Tag |
| --- | --- | --- |
| `python -m pytest tests/unit` (Python 3.12, as in CI) | **54 passed** | Run |
| `ruff check .` (listed in the README as a local check) | **12 findings** (11 auto-fixable) | Run |
| Quality SQL against 14 edge rows vs the Python rules | Identical with ANSI off. With ANSI on, 2 rows raise `CANNOT_PARSE_TIMESTAMP` instead of being quarantined | Reproduced |
| Gold SQL vs Python on 3,000 synthetic orders (11,254 events) | RFM, seller delivery, and review trend identical. `average_order_value` differs by 0.01 on 6 of 594 days, `average_price` on 4 of 4,415 rows | Reproduced |
| The job's `revenue_validation` check on that SQL output | **Fails** ("average order value"). With prices cast to `DECIMAL` before summing it **passes** | Reproduced |
| Gold SQL with Olist's native `YYYY-MM-DD HH:MM:SS` dates | ANSI on: `seller_delivery` and `review_trend` raise. ANSI off: on-time orders become 0 and all reviews collapse into one null date | Reproduced |
| Any Databricks run | None in the repository | — |

## Where Databricks features sit

| Feature | Used? | Where |
| --- | --- | --- |
| Lakeflow pipelines (`from pyspark import pipelines as dp`) | Yes | `pipelines/retailpulse/{silver,gold}` |
| AUTO CDC (`dp.create_auto_cdc_flow`) | Yes, SCD 1 and SCD 2 | `silver/orders_current.py`, `silver/products_history.py` |
| Expectations | Yes | `expect_all_or_drop`, `expect_or_fail`, `expect_or_drop` |
| Unity Catalog | Yes: 4 schemas, 7 managed volumes, functions, row filter, mask, tags, grants | `resources/` |
| Lakeflow Jobs | Yes, one job with three tasks | `resources/retailpulse_refresh.job.yml` |
| Genie agent (formerly Genie space) | Yes, deployed as a bundle resource | `resources/retailpulse.genie.yml` |
| Declarative Automation Bundles | Yes, direct engine, `dev` and `prod` targets | `databricks.yml` |
| Auto Loader | **No** | Named as the next step in the case-study site |

## Run the local checks

```bash
uv sync
uv run pytest            # 54 tests, no workspace needed
uv run ruff check .      # currently 12 findings (F14)
python -m retailpulse.replay_events --input olist_orders_dataset.csv --output batches
```

Deploying needs a Databricks Free Edition workspace. Follow [RUNBOOK.md](RUNBOOK.md) step by step, because the governance SQL has to be applied between deploy and the first refresh.

## Known gaps

| ID | Severity | Gap |
| --- | --- | --- |
| F1 | High | Gold computes averages in `DOUBLE`, so the job's own revenue check fails on cent rounding. Reproduced locally |
| F2 | High | Timestamp parsing accepts one format. Depending on ANSI mode, other formats either fail the update or silently zero the on-time rate. Reproduced locally |
| F3 | High | `dev` and `prod` share the `silver`, `gold`, and `governance` schemas. The repository's docs say destroying `dev` drops them |
| F4 | High | Nothing has run on Databricks: AUTO CDC, expectations, the row filter and mask, Genie, the job, and the deploy are unproven there |

All 19 findings are in [PROJECT_COMPLETION.md](PROJECT_COMPLETION.md).

## Documentation map

| Document | Read it for |
| --- | --- |
| [PROJECT_OVERVIEW](PROJECT_OVERVIEW.md) | Problem, scope, milestones, numbers |
| [MEDALLION_ARCHITECTURE](MEDALLION_ARCHITECTURE.md) | Layers as built and as documented, pipeline settings |
| [DATA_CONTRACTS](DATA_CONTRACTS.md) | Every dataset's grain, key, and columns, plus the event contract |
| [DATA_QUALITY](DATA_QUALITY.md) | Expectations, quarantine, the check task, the parity reproduction |
| [AUTO_CDC](AUTO_CDC.md) | SCD Type 1 and Type 2, sequencing, out-of-order events |
| [UNITY_CATALOG](UNITY_CATALOG.md) | Namespace, volumes, functions, tags, grants |
| [SECURITY_MODEL](SECURITY_MODEL.md) | Roles, row filter, ZIP mask, identities, threats |
| [GENIE_AGENT](GENIE_AGENT.md) | The Genie agent's instructions, measures, and evaluation |
| [OBSERVABILITY](OBSERVABILITY.md) | What can be seen today and what to add |
| [CI_CD](CI_CD.md) | GitHub Actions and bundle deployment |
| [RUNBOOK](RUNBOOK.md) | First deploy, daily operation, failure playbooks |
| [INTERVIEW_GUIDE](INTERVIEW_GUIDE.md) | 325 questions in 7 topics |
| [PORTFOLIO_SUMMARY](PORTFOLIO_SUMMARY.md) | One-page summary |
| [PROJECT_COMPLETION](PROJECT_COMPLETION.md) | Verification, findings, readiness |

The repository's own design notes are in [docs/](docs/architecture.md). These documents cite them rather than repeat them.
