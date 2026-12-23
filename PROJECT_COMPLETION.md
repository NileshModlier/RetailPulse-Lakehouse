# Project Completion

**What RetailPulse delivers, what was verified on 29 November 2026, the 19 findings, and the gates before it could run for real users**

> **Evidence boundary.** "Complete" here means milestones M1 to M5 are **defined in code and specified in tested Python**. Nothing has run on a Databricks workspace as far as the repository shows. This review ran the unit tests and lint, and reproduced the pipeline SQL in local PySpark 4.0.1 with synthetic data. Local Spark doesn't run expectations, AUTO CDC, Unity Catalog policies, Genie, or jobs.

---

## 1. Summary

| Area | Status |
| --- | --- |
| Business rules | **Specified and tested.** 54 unit tests pass |
| Pipeline, CDC, governance, Genie, job, deploy | **Defined.** Never run |
| SQL correctness | **Mostly confirmed locally.** RFM, delivery, and reviews match the specification. Two averages differ by a cent on some rows, which fails the job's own check (F1). Date handling is fragile (F2) |
| Environment isolation | **Not safe.** `dev` and `prod` share three schemas (F3) |
| Readiness | Portfolio-ready with honest framing. **Not** ready for a daily production run until F1 to F3 are fixed and one workspace run is recorded (F4) |

## 2. Brief versus repository

| Technology in the brief | In the repository | Evidence |
| --- | --- | --- |
| Databricks | Free Edition target, serverless only | Defined |
| Auto Loader | **Not used.** Silver reads landing JSON with `spark.readStream.json`. The repository and its case-study site say this was deliberate, with Auto Loader as the next step | Not built |
| Lakeflow Pipelines | One serverless pipeline, `from pyspark import pipelines as dp` | Defined |
| AUTO CDC | `create_auto_cdc_flow`: SCD Type 1 orders, SCD Type 2 products | Defined. Behaviour Specified (8 tests) |
| Unity Catalog | 4 schemas, 7 volumes, row filter, column mask, tags, 3 views, grants | Defined. Policy Specified (10 tests) |
| Genie Agent | Bundle-deployed Genie agent with measures, examples, benchmarks | Defined |
| Lakeflow Jobs | `retailpulse_refresh`: replay, pipeline full refresh, checks, daily | Defined. Checks Specified (14 tests) |
| GitHub Actions | pytest on PRs, bundle deploy to `prod` from `main` | Defined. Test step Run locally |

## 3. Verification on 29 November 2026

| Check | Result | Tag |
| --- | --- | --- |
| `python -m pytest tests/unit -q` on Python 3.12.3 | 54 passed in 0.25 s | Run |
| `ruff check .` (ruff 0.17.6) | 12 findings, 11 auto-fixable | Run |
| Quality SQL vs Python, 14 edge rows plus an impossible date, ANSI off | Identical | Reproduced |
| Same, ANSI on | 13 identical. 2 rows raise `CANNOT_PARSE_TIMESTAMP` | Reproduced |
| Replay of 3,000 synthetic orders | 11,254 events, all pass the rules. 3,000 current orders | Reproduced |
| Gold SQL vs Python, contract date format | RFM (848), seller delivery (40), review trend (612) identical. `average_order_value` off by 0.01 on 6 of 594 days. `average_price` off by 0.01 on 4 of 4,415 rows | Reproduced |
| Job `revenue_validation` on that output | Fails | Reproduced |
| Same, with `price` cast to `DECIMAL(18,2)` before summing | 0 differences, check passes | Reproduced |
| Gold SQL with Olist-native dates | ANSI on: 2 views raise. ANSI off: on-time orders 0 for all sellers, reviews collapse to one null date | Reproduced |
| Databricks product facts used in the documents | Checked against Databricks documentation | Cited |
| Any workspace run | None in the repository | — |

## 4. Deliverables by milestone

| Milestone | Delivered | Evidence |
| --- | --- | --- |
| M1 Replay engine | Snapshot to status events, deterministic ids and order, JSON batches | Specified, 8 tests |
| M2 Silver | Clean, quarantine, SCD1 orders, SCD2 products | Defined. 13 tests |
| M3 Gold | 5 KPI views, Genie agent, 4 dashboards | Defined. 9 tests. SQL Reproduced |
| M4 Governance | `customer_geo`, filter, mask, views, tags, grants | Defined. 10 tests |
| M5 Delivery | Job, checks, CI deploy | Defined. 14 tests |
| Documentation | 15 documents in this set, plus 9 repository design notes | This set |

## 5. Findings

| ID | Severity | Finding | Covered in |
| --- | --- | --- | --- |
| F1 | **High** | Gold averages use `DOUBLE`, so `average_order_value` and `average_price` differ from the specification by a cent on some rows, and the job's `revenue_validation` fails. Fix verified locally | [DATA_QUALITY](DATA_QUALITY.md) |
| F2 | **High** | Timestamps parse in one format. ANSI on: malformed values fail the update instead of quarantining, and two gold views raise on Olist's native dates. ANSI off: on-time rate silently 0, reviews collapse to one null date | [DATA_QUALITY](DATA_QUALITY.md) |
| F3 | **High** | `dev` and `prod` share `silver`, `gold`, and `governance`. Destroying `dev` drops production tables and `principal_scope`. Both pipelines define the same tables | [UNITY_CATALOG](UNITY_CATALOG.md) |
| F4 | **High** | No workspace run: AUTO CDC, expectations, filter and mask, grants, Genie, dashboards, job, and deploy are unproven on Databricks | [AUTO_CDC](AUTO_CDC.md) |
| F5 | Medium | The clean table filters before its expectations, so expectation metrics can't show a failure. Quarantine is unmonitored | [DATA_QUALITY](DATA_QUALITY.md) |
| F6 | Medium | Five inputs have no producer or stated format. `products_history` has no source data | [DATA_CONTRACTS](DATA_CONTRACTS.md) |
| F7 | Medium | Bronze is empty and Auto Loader isn't used. No ingest metadata or raw retention | [MEDALLION_ARCHITECTURE](MEDALLION_ARCHITECTURE.md) |
| F8 | Medium | Every run is a full refresh. Gold reads volumes and sums `DOUBLE`, so it can't refresh incrementally | [MEDALLION_ARCHITECTURE](MEDALLION_ARCHITECTURE.md) |
| F9 | Medium | Genie benchmarks repeat the 5 trusted examples word for word | [GENIE_AGENT](GENIE_AGENT.md) |
| F10 | Medium | No job or pipeline notifications, freshness, volume, or delivery checks. No quality history | [OBSERVABILITY](OBSERVABILITY.md) |
| F11 | Medium | Personal token deploys `prod` on every `main` push without approval. `setup-cli@main` unpinned. No validate or lint on PRs. No post-deploy run | [CI_CD](CI_CD.md) |
| F12 | Medium | Group visibility on Free Edition, refresh-time filter identity, and tag and grant persistence are unverified. The deployer is a permanent admin | [SECURITY_MODEL](SECURITY_MODEL.md) |
| F13 | Low | No test executes the SQL against the specification | [DATA_QUALITY](DATA_QUALITY.md) |
| F14 | Low | `ruff check .` reports 12 findings. CI doesn't lint | [CI_CD](CI_CD.md) |
| F15 | Low | `governance.check_results` is created implicitly, outside the bundle and contract | [DATA_CONTRACTS](DATA_CONTRACTS.md) |
| F16 | Low | Replay deletes old batches before writing new ones, so a failure leaves a partial set | [RUNBOOK](RUNBOOK.md) |
| F17 | Low | The Genie review score measure weights rounded daily averages | [GENIE_AGENT](GENIE_AGENT.md) |
| F18 | Low | Repository docs disagree with the code (bronze, naming, "no datasets implemented", retail subject areas) | [MEDALLION_ARCHITECTURE](MEDALLION_ARCHITECTURE.md) |
| F19 | Low | SCD2 `__START_AT`/`__END_AT` are structs, which complicates point-in-time joins. No delete handling | [AUTO_CDC](AUTO_CDC.md) |

**Totals:** 0 critical, 4 high, 8 medium, 7 low.

## 6. Readiness gates

| Gate | Before | Status | Closes |
| --- | --- | :---: | --- |
| Gold money arithmetic in `DECIMAL` | First scheduled run | ✗ (fix verified locally) | F1 |
| `try_to_timestamp` everywhere, input formats in the contract | First scheduled run | ✗ | F2, F6 |
| Separate schemas per target | Deploying both targets | ✗ | F3 |
| One recorded workspace run: job success, `check_results`, access test per role, Genie sample questions | Calling anything "working on Databricks" | ✗ | F4, F12 |
| Notifications and a freshness check | Relying on the daily run | ✗ | F10 |
| Approval gate and pinned actions on deploy | Automated production deploys | ✗ | F11 |
| Unit tests | Merge | ✓ Run | — |
| Lint clean | Merge | ✗ | F14 |

## 7. Next sprint

| # | Work | Estimate | Closes |
| ---: | --- | --- | --- |
| 1 | `DECIMAL` sums in `gold_sql.py`. Parity test with local PySpark in CI | 0.5 day | F1, F13 |
| 2 | `try_to_timestamp` in rules and gold SQL. Input formats in the contract. Replay emits `delivery_promises` | 1 day | F2, F6 |
| 3 | Target-specific schema names, pipeline config for table names | 1 day | F3 |
| 4 | First `dev` run on a workspace. Record job, checks, access test, Genie answers | 1 day | F4, F12 |
| 5 | Remove the pre-filter on clean. Quarantine threshold. Notifications. `quality_daily` history | 1 day | F5, F10 |
| 6 | Pin actions, GitHub environment approval, ruff in CI, validate on PRs | 0.5 day | F11, F14 |
| 7 | Expanded Genie benchmarks (about 40 questions) and a first scored run | 1 day | F9, F17 |
| 8 | Bronze with Auto Loader and unique batch names, then drop `full_refresh` | 2 days | F7, F8, F16 |

Estimates are judgement for one engineer, not measurements.

## 8. Documentation set

[README](README.md) · [PROJECT_OVERVIEW](PROJECT_OVERVIEW.md) · [MEDALLION_ARCHITECTURE](MEDALLION_ARCHITECTURE.md) · [DATA_CONTRACTS](DATA_CONTRACTS.md) · [DATA_QUALITY](DATA_QUALITY.md) · [AUTO_CDC](AUTO_CDC.md) · [UNITY_CATALOG](UNITY_CATALOG.md) · [SECURITY_MODEL](SECURITY_MODEL.md) · [GENIE_AGENT](GENIE_AGENT.md) · [OBSERVABILITY](OBSERVABILITY.md) · [CI_CD](CI_CD.md) · [RUNBOOK](RUNBOOK.md) · [INTERVIEW_GUIDE](INTERVIEW_GUIDE.md) · [PORTFOLIO_SUMMARY](PORTFOLIO_SUMMARY.md)

## 9. Sign-off

| Role | Name | Decision | Date |
| --- | --- | --- | --- |
| Author | Nilesh P Raghavan | Built and documented | |
| Reviewer | | Approve for portfolio use. **Not** approved for scheduled production runs until gates 1 to 4 close | |
