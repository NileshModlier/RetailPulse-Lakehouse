# Data Quality

**Three silver rules and a quarantine, a daily check task that re-derives revenue, a catalogue of known Olist quirks, and what a local reproduction found when the SQL met the specification**

> **Evidence boundary.** Rules and checks are read from `src/retailpulse/quality.py`, `checks.py`, and the pipeline code. Their Python versions are covered by unit tests that were **run** here (54 pass). The SQL versions were **reproduced** in local PySpark 4.0.1 on 29 November 2026 against 14 edge rows and 3,000 synthetic orders. That isn't Databricks: local Spark doesn't run expectations, AUTO CDC, or pipelines. No quality metrics from a workspace exist.

---

## 1. Where quality is enforced

```mermaid
flowchart LR
  E[Event batches] --> C{3 rules}
  C -->|all pass| CL[silver.order_events_clean]
  C -->|any fail| QU[silver.order_events_quarantine<br/>failed_rules]
  QU -->|failed_rules empty| X[update fails]
  CL --> AC[AUTO CDC] --> G[gold]
  G --> CK{checks task}
  CK -->|row per check| R[(governance.check_results)]
  CK -->|any fail| F[task exits 1]
```

| Stage | Mechanism | Severity |
| --- | --- | --- |
| Silver events | `expect_all_or_drop` with 3 rules on clean. Same predicates fill `failed_rules` on quarantine | Drop and keep the evidence |
| Quarantine guard | `expect_or_fail("quarantine_has_failed_rule", "size(failed_rules) > 0")` | Fail the update |
| `customer_geo` | `expect_or_drop("customer_id_present")` | Drop |
| After the pipeline | Checks task: reconciliation, revenue validation, known quirks | Fail the job run |

## 2. The silver rules

| Rule | Passes when | SQL shape |
| --- | --- | --- |
| `valid_order_id` | `order_id` is 32 hex characters | `order_id IS NOT NULL AND order_id RLIKE '^[0-9a-fA-F]{32}$'` |
| `known_status` | `status` is one of the 8 replay statuses | `status IS NOT NULL AND status IN (...)` |
| `sensible_time` | Both timestamps are `YYYY-MM-DDTHH:MM:SS`, purchase in `[2016-01-01, 2030-01-01)`, event between purchase and purchase + 180 days | Regex shape check, `to_timestamp`, range checks |

Good design choices:

- **One source of truth for each rule.** The regex, the status list, the window, and the bounds are constants. `quality.py` builds both the Python predicate and the SQL text from them.
- **Nulls can't slip through.** Each SQL predicate starts with `IS NOT NULL`, so a failing row is `false`, not `null`. Without that, a null row would satisfy neither the clean filter nor `NOT (clean)`.
- **Evidence kept.** Quarantine keeps the whole event and the names of every rule it missed, in contract order.

## 3. Two problems in how the rules run

### 3.1 The expectations never see a failure (F5)

`order_events_clean` returns `stream.where(clean_where_sql())`, and is decorated with `expect_all_or_drop(EXPECTATIONS)` on the same predicates. The filter runs first, so the expectations only ever see rows that already pass. On Databricks, the pipeline's data quality metrics for that table would show no dropped records on every run, even on a bad day. The only real signal is the quarantine row count, and nothing watches it.

**Fix:** remove the `.where` from the clean table and let `expect_all_or_drop` do the dropping, so the event log records how many rows each rule dropped. Keep the quarantine table for the evidence. Add an alert on the quarantine share (see [OBSERVABILITY](OBSERVABILITY.md)).

### 3.2 ANSI mode turns a quarantine into a failed update (F2)

`sensible_time` checks the shape with a regex and then calls `to_timestamp`. SQL doesn't promise to evaluate `AND` left to right, so `to_timestamp` can run on a value the regex rejected. With ANSI mode on, `to_timestamp` raises on bad input instead of returning null. Databricks documents ANSI mode as on by default in Databricks Runtime 17.0 and above. Whether the pipeline's `CURRENT` channel runs with it on wasn't confirmed.

Reproduced locally, 14 edge rows plus one impossible date:

| Mode | Result |
| --- | --- |
| ANSI off | All 15 rows: SQL and Python agree on every rule. `2018-02-30T10:00:00` is rejected by both |
| ANSI on | 13 rows agree. **2 rows raise `CANNOT_PARSE_TIMESTAMP`**: a space-separated timestamp (`2018-01-01 10:00:00`) and an impossible date (`2018-02-30T10:00:00`) |

In normal operation the replay engine always writes well-formed timestamps, so this path needs a malformed batch to trigger. But the quarantine exists for exactly that case, and under ANSI it would fail the whole update instead. **Fix:** use `try_to_timestamp`, which returns null on bad input, in all rule and gold SQL.

## 4. The checks task

`jobs/checks_task.py` reads silver, gold, and the order-item files, runs three checks, appends one row per check to `governance.check_results`, and exits 1 if any failed.

| Check | Passes when |
| --- | --- |
| `reconciliation` | Distinct orders in clean events equal `orders_current`, with one row per order |
| `revenue_validation` | Each day's revenue equals the Python specification. `revenue + freight = gross_revenue`. `average_order_value` equals revenue divided by orders, rounded half-up to cents |
| `known_quirks` | Every unusual status is a known quirk, and no delivered order also has `invoiced` or `processing` |

Known quirks are counted, not fixed:

| Quirk | Meaning | Fails? |
| --- | --- | --- |
| `cancelled_spelling` | British spelling seen in clean or quarantine | No |
| `missing_approval` | Orders with no `approved` event | No |
| `estimated_delivery_ignored` | The estimate isn't a status. Recorded as 0 | Only if an unknown status appears |
| `no_invented_statuses` | Delivered orders that also have `invoiced` or `processing` | **Yes**, when not 0 |
| `freight_excluded` | Saleable lines that carry freight | No |
| `canceled_excluded` | Current orders that are canceled or unavailable | No |

This is a strong pattern: the job checks its own published numbers against an independent implementation every day, and stores the result where it can be queried.

## 5. Parity reproduction: SQL against the specification

The script generated 3,000 synthetic orders with seed 42 (Olist-shaped ids, statuses, items, reviews, customers, and promises). It replayed them with the repository's engine (11,254 events, all clean), applied the SCD Type 1 specification, ran the five gold SQL statements in local Spark, and compared them with the Python builders.

### 5.1 With the contract's timestamp format

| Dataset | Rows | Differences |
| --- | ---: | --- |
| `daily_sales` | 594 days | **6 days**: `average_order_value` lower by 0.01 in SQL |
| `seller_delivery` | 40 sellers | None |
| `customer_rfm` | 848 people | None, including the `NTILE` tie-breaks |
| `review_trend` | 612 days | None (ANSI off). **Raises** with ANSI on, because half the synthetic review dates were date-only, a form the unit tests treat as valid |
| `product_price_history` | 4,415 rows | **4 rows**: `average_price` lower by 0.01 in SQL |
| Checks task `revenue_validation` on the SQL output | — | **Fails**: "average order value" |

**Cause (F1).** The input schema reads `price` as `DOUBLE`. The SQL computes `CAST(SUM(price) / COUNT(DISTINCT order_id) AS DECIMAL(18, 2))`, so a true 343.455 is held as 343.45499… and rounds down. The specification uses exact decimals and rounds half-up to 343.46. Revenue totals happened to match, but the check compares the average to the cent and fails.

**Fix, verified locally:** sum `CAST(price AS DECIMAL(18, 2))` in both averages. After that change: 0 differences in both views, and `revenue_validation` passes. It also lets materialized views refresh incrementally, which Databricks documents as blocked by `SUM` or `AVG` over `DOUBLE`.

### 5.2 With Olist's native timestamps (`YYYY-MM-DD HH:MM:SS`) in reviews and promises

| Dataset | ANSI on | ANSI off |
| --- | --- | --- |
| `seller_delivery` | Raises `CANNOT_PARSE_TIMESTAMP` | **0 on-time and 0 late orders for every seller**, while `delivered_orders` stays correct. 160 differences |
| `review_trend` | Raises | **One row with a null date** instead of 615 days |
| Python specification | Correct either way. It reads the first 10 characters | |

Nothing in the repository says which format the gold inputs must use (F2, F6). The silent ANSI-off result is the worse of the two: the on-time rate would show 0% in Genie and the dashboard, and no check covers delivery.

## 6. What isn't checked

| Gap | Risk | Add |
| --- | --- | --- |
| Gold grain uniqueness | Duplicate keys reach Genie | `expect_or_fail` on a windowed count, or a check-task assertion per view |
| Delivery and review numbers | F2's silent zeros pass every check | Check that `on_time + late = delivered`, and that every review date is non-null |
| Quarantine share | A bad batch is dropped quietly | Fail or alert above a threshold, such as 1% of events |
| Input volumes | Missing or empty input still "succeeds" | Row-count floor per input, freshness of the newest file |
| SQL versus Python | The two can drift. Today they're compared only as text | Run the parity script in CI with local Spark (F13) |

## 7. Findings

| ID | Severity | Finding |
| --- | --- | --- |
| F1 | High | `DOUBLE` arithmetic in two gold averages makes the job's revenue check fail. Reproduced locally, with a verified fix |
| F2 | High | Single-format timestamp parsing. ANSI on: updates fail. ANSI off: silent wrong delivery and review metrics. Reproduced locally |
| F5 | Medium | The clean table filters before its expectations, so the expectations can't report a failure. Quarantine is unmonitored |
| F13 | Low | No test executes the SQL against the specification |
