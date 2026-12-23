# Project Overview

**Why RetailPulse exists, what it covers, how it was delivered in five milestones, and what it deliberately leaves out**

> **Evidence boundary.** Scope, milestones, and decisions come from the repository's `docs/` folder and code (status "M5 delivery"). Nothing here has been observed running on Databricks. Counts are from the source tree on 29 November 2026. The data is the public Olist Brazilian e-commerce dataset. The retail store subject areas (point of sale, stores, inventory, promotions) described in `docs/business-context.md` are **planned, not built**.

---

## 1. Problem

Executives want daily revenue, delivery performance, review sentiment, and customer value, and they want to ask for them in plain language. The source is a public order history published as **snapshots**: one row per order with its current status and a few timestamps. A snapshot can't show how an order moved through its life, and it can't be loaded incrementally as change data.

RetailPulse turns that snapshot into what a lakehouse expects: an ordered stream of status events with stable ids. It then builds the current state and history with AUTO CDC, publishes KPIs whose definitions are written down and tested, and protects the one person-level geographic table with Unity Catalog policies.

## 2. Goals

| Goal | How it's met | Evidence |
| --- | --- | --- |
| Replayable, deterministic events from snapshots | UUID5 `event_id` from `order_id:status`. A stable ordering rule | Specified (8 tests) |
| Trust boundaries in silver | Three rules, a quarantine table that lists the failed rules, a fail-the-update guard on the quarantine | Defined, rules Specified |
| Correct current state despite late events | AUTO CDC SCD Type 1 sequenced by `(event_time, status_rank)` | Defined, behaviour Specified |
| Attribute history | AUTO CDC SCD Type 2 for product category and weight | Defined, behaviour Specified |
| KPIs with one definition | Python functions are the specification. The SQL implements them. The job re-checks revenue daily | Specified. SQL Reproduced |
| Least-privilege customer geography | Row filter by state, ZIP prefix mask, three roles, deny by default | Defined, policy Specified |
| Natural-language access | A Genie agent over the aggregate gold tables only | Defined |
| Repeatable delivery | One bundle, `dev` and `prod` targets, GitHub Actions deploy | Defined |

## 3. Users and roles

| Role | Uses | Access (from `docs/governance.md`) |
| --- | --- | --- |
| Retail Admin | Everything, including clear ZIP prefixes | All gold tables, all customer rows |
| Analyst | KPIs and customer segments | All gold tables. ZIP prefix shows the first two characters |
| Regional Manager | Customer geography for assigned states | National gold tables and `customer_geo` rows for assigned states. **No** `customer_rfm` |
| Data engineering | Pipeline health, quarantine, contracts | Workspace access, not a named role |
| Executives | Genie and dashboards | Through one of the three roles |

## 4. Scope

| In scope | Out of scope (repository's own list) |
| --- | --- |
| Olist orders, items, reviews, customers, delivery promises | Clickstream, loyalty, customer identity resolution |
| Product attribute history (SCD Type 2) | Pricing optimisation and forecasting models |
| Five executive KPIs and customer geography | Reverse ETL to the point-of-sale system |
| One Free Edition workspace, `dev` and `prod` targets | Multiple workspaces or a separate production account |
| Python and SQL | Scala, R, classic clusters, Lakeflow Connect CDC connectors |

## 5. Milestones

| Milestone | Delivered | Key files | Evidence |
| --- | --- | --- | --- |
| **M1** Replay engine | Snapshot to status events, JSON batches of 1,000 | `src/retailpulse/events.py`, `replay_events.py` | Specified, 8 tests |
| **M2** Silver | Clean and quarantine tables, AUTO CDC SCD 1 and SCD 2 | `pipelines/retailpulse/silver/*`, `quality.py`, `cdc.py` | Defined. Rules and CDC Specified, 13 tests |
| **M3** Gold, Genie, dashboards | Five materialized views, Genie agent, four dashboards | `gold/*`, `gold_sql.py`, `retailpulse.genie.yml`, `dashboards/` | Defined. KPIs Specified, 9 tests. SQL Reproduced |
| **M4** Governance | `customer_geo` with row filter and mask, three views, tags, grants | `governance*.py`, `resources/governance.*.sql` | Defined. Policy Specified, 10 tests |
| **M5** Delivery | Daily job, checks task, GitHub Actions deploy | `retailpulse_refresh.job.yml`, `jobs/`, `checks.py`, `ci.yml` | Defined. Checks Specified, 14 tests |
| Planned | Bronze datasets, retail subject areas, integration tests | `docs/business-context.md`, `docs/data-contract.md` | Not built |

## 6. Numbers

| Item | Count |
| --- | --- |
| Unity Catalog schemas created by the bundle | 4 (`{target schema}`, `silver`, `gold`, `governance`) |
| Managed volumes | 7 |
| Silver tables | 4 |
| Gold materialized views | 6 (5 KPI views and `customer_geo`) |
| Governance objects | 1 table, 2 functions, 3 views, plus `check_results` written by the job |
| Expectations | 3 drop rules on clean, 1 fail rule on quarantine, 1 drop rule on `customer_geo` |
| Job tasks | 3 (replay, pipeline full refresh, checks) |
| Genie | 5 sample questions, 7 instruction lines, 5 measures, 1 filter, 1 expression, 5 trusted SQL examples, 5 benchmarks |
| Dashboards | 4 |
| Unit tests | 54 (all pass, Run) |
| Python in `src/retailpulse` | about 1,780 lines |
| Pipeline code | about 350 lines |
| Tests | about 1,210 lines |
| Repository design docs | 9 files, about 6,700 words |

## 7. Design principles visible in the code

1. **Specification first.** Each rule exists twice: a readable Python function with tests, and the SQL that runs. The SQL is derived from the same constants where possible (`quality.py` builds both from one regex and one window).
2. **Deny by default.** A missing role sees no customer rows and a `*****` ZIP prefix. Grants name three groups and never `account users`.
3. **Fail loudly on impossible states.** A quarantine row with no failed rule fails the update. A delivered order that also has `invoiced` or `processing` fails the checks.
4. **Record known quirks instead of hiding them.** The British spelling `cancelled`, missing approvals, and freight are counted, not silently fixed.
5. **Fit the platform's limits.** One pipeline, serverless only, one warehouse, no catalog creation, no service principal, all from Free Edition.

## 8. Platform constraints

The repository is built for Databricks Free Edition. Databricks' own limitations page confirms: serverless compute only, one active pipeline per pipeline type, a maximum of 5 concurrent job tasks per account, one 2X-Small SQL warehouse, no custom workspace storage locations, no Lakeflow Connect CDC database connectors, no R or Scala, no account console or account APIs, no SSO or SCIM, and compute shut down for the rest of the day when the quota is exceeded. The repository adds that Free Edition has no service principal, which is why CI uses a personal access token.

## 9. Related documents

[MEDALLION_ARCHITECTURE](MEDALLION_ARCHITECTURE.md) · [AUTO_CDC](AUTO_CDC.md) · [SECURITY_MODEL](SECURITY_MODEL.md) · [PROJECT_COMPLETION](PROJECT_COMPLETION.md)
