# RetailPulse Lakehouse: Portfolio Summary

**A Databricks lakehouse that replays order snapshots as events, builds current state and history with AUTO CDC, publishes tested KPIs, and protects customer geography with Unity Catalog**

> **Evidence boundary.** Built for Databricks Free Edition and **defined** as a bundle. It **hasn't run on a workspace** yet. The business rules are specified in Python with 54 passing unit tests, and the pipeline SQL was reproduced in local Spark against synthetic data on 29 November 2026. Auto Loader isn't used, and bronze is empty. The data is the public Olist e-commerce dataset.

---

## The problem

Executives want revenue, delivery, review, and customer-value numbers they can trust and ask about in plain language. The source is a set of order **snapshots**: one row per order, with its current status and a few timestamps. That can't be loaded as change data, and it hides how each order got where it is.

## What I built

| Part | What it does |
| --- | --- |
| Replay engine (Python) | Turns each order row into the status events it can prove, with deterministic UUID5 ids and a stable order. Never invents a status |
| Silver (Lakeflow) | Three quality rules, a quarantine table naming every failed rule, and a guard that fails the update if quarantine and rules ever disagree |
| AUTO CDC | Current order as SCD Type 1, sequenced by business time then status rank, so late events never roll an order backwards. Product category and weight history as SCD Type 2 |
| Gold | Daily revenue, seller on-time rate, customer RFM, review trend, and observed price, each with a written, tested definition |
| Unity Catalog | Customer geography with a state row filter, a ZIP prefix mask, three roles, `pii` tags, and deny by default |
| Genie agent and dashboards | Natural-language KPIs with trusted SQL and measures, and four AI/BI dashboards using the same formulas |
| Operations | A daily job that replays, refreshes, then re-derives revenue independently and records the result |
| CI/CD | GitHub Actions tests every change and deploys the bundle from `main` |

```mermaid
flowchart LR
  O[Order snapshots] --> R[Replay<br/>events]
  R --> S[Silver<br/>rules + quarantine]
  S -->|AUTO CDC| C[Current orders<br/>product history]
  C --> G[Gold KPIs]
  G --> GE[Genie agent]
  G --> D[Dashboards]
  G --> CK[Daily checks]
```

## Design choices worth discussing

1. **One definition per KPI**, used by the Python specification, the SQL, the Genie measures, and the dashboards. "On-time rate" is always a ratio of sums.
2. **Sequence by business time, tie-break by rank.** That's what makes AUTO CDC correct when events arrive late.
3. **Quarantine with reasons, not silent drops.** Every rejected event says which rule it failed.
4. **The job checks its own output** against an independent implementation every day.
5. **Built inside Free Edition's limits:** one pipeline, serverless only, no catalog creation, no service principal.

## Evidence

| Claim | Evidence |
| --- | --- |
| Replay, rules, CDC semantics, KPIs, access policy, checks | 54 unit tests, **Run** |
| Gold SQL matches the specification | Local PySpark run on 3,000 synthetic orders: three views identical, two off by a cent on a few rows (fixed locally) |
| Pipeline, CDC, governance, Genie, job on Databricks | **Defined**, not yet run |

## What my own review found

| Finding | Why it matters |
| --- | --- |
| **F1** Two gold averages use floating-point arithmetic | The daily revenue check would fail on cent rounding. Casting to `DECIMAL` fixes it, verified locally |
| **F2** Dates parse in one format | Olist's native date format would either fail the update or silently show a 0% on-time rate |
| **F3** Dev and prod share three schemas | Destroying the dev deployment would drop production tables and the access table |
| **F4** Not yet run on Databricks | The CDC and governance behaviour is specified and tested in Python, not observed on the platform |

All 19 findings, with fixes and a sprint plan, are in [PROJECT_COMPLETION](PROJECT_COMPLETION.md).

## Skills shown

| Area | Shown by |
| --- | --- |
| Lakeflow pipelines | Streaming tables, materialized views, expectations, quarantine, one-pipeline medallion |
| CDC | AUTO CDC SCD Type 1 and 2, struct sequencing, out-of-order handling, a Python specification of both |
| Data modelling | Event contract, grains and keys, RFM with deterministic `NTILE` tie-breaks |
| Governance | Row filters, column masks, tags, restricted views, deny-by-default grants |
| Semantic layer | Genie instructions, measures, synonyms, trusted SQL |
| Platform engineering | Declarative Automation Bundles, Lakeflow Jobs, GitHub Actions |
| Engineering judgement | Finding a cent-rounding defect and a date-format trap by running the SQL against the specification |

## Links

[README](README.md) · [AUTO_CDC](AUTO_CDC.md) · [SECURITY_MODEL](SECURITY_MODEL.md) · [INTERVIEW_GUIDE](INTERVIEW_GUIDE.md) · [GitHub](https://github.com/NileshModlier)
