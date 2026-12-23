# Silver layer

M2 publishes four tables in the Unity Catalog schema `silver`. The pipeline is still `retailpulse_medallion`. Quality rules decide which order events are trustworthy. AUTO CDC builds the current order and the product history, including events that arrive out of order.

The M1 replay engine stays a local Python program. These tables read the JSON it writes. They do not use Auto Loader.

## Tables

| Table | Kind | Grain | Key |
| --- | --- | --- | --- |
| `silver.order_events_clean` | Streaming table | One order event that passed every rule | `event_id` |
| `silver.order_events_quarantine` | Streaming table | One order event that failed a rule | Source event, with `failed_rules` |
| `silver.orders_current` | AUTO CDC SCD Type 1 | One current row per order | `order_id` |
| `silver.products_history` | AUTO CDC SCD Type 2 | One product version | `product_id`, `__START_AT` |

`__END_AT` is null on the current product version. A closed version ends where the next version starts.

## Rules

All three rules are expectations on `silver.order_events_clean` (`expect_all_or_drop`). The same predicates fill `failed_rules` on the quarantine table. A quarantine row with an empty `failed_rules` array fails the update.

| Rule | Passes when |
| --- | --- |
| `valid_order_id` | `order_id` is a 32-character hexadecimal string, matching an Olist order id |
| `known_status` | `status` is one of `created`, `approved`, `invoiced`, `processing`, `shipped`, `delivered`, `canceled`, `unavailable` |
| `sensible_time` | `purchase_ts` and `event_time` are `YYYY-MM-DDTHH:MM:SS`, the purchase is in `[2016-01-01, 2030-01-01)`, and `event_time` is between the purchase and 180 days after it |

`cancelled` is not a known status. The replay engine writes `canceled` before a batch is published. A row that still says `cancelled` is quarantined.

Null comparisons are written so a null does not slip past both tables. A failing predicate is false, not null, and the row is quarantined.

## Quarantine

`order_events_clean` and `order_events_quarantine` each read the landing JSON. A row that fails validation is still stored. `failed_rules` lists the missed rule names in the order `valid_order_id`, `known_status`, `sensible_time`.

Landing path: `/Volumes/{catalog}/silver/order_events`

Each file is one M1 batch document with an `events` array. The silver stream explodes that array.

## Orders current (SCD Type 1)

AUTO CDC applies `silver.order_events_clean` into `silver.orders_current`.

| Setting | Value |
| --- | --- |
| Keys | `order_id` |
| Sequence | `event_time`, then `status_rank` |
| Stored as | SCD Type 1 |

The current row is the event with the greatest sequence. A delivered event that is already applied stays in place when an older `created` event arrives later. Two events with the same `event_time` are ordered by `status_rank`, so `invoiced` wins over `approved` at that timestamp. Applying the same event twice leaves one row.

## Products history (SCD Type 2)

Product changes are JSON lines in `/Volumes/{catalog}/silver/product_changes`:

| Column | Role |
| --- | --- |
| `product_id` | Key |
| `category_name` | Tracked attribute |
| `weight_g` | Tracked attribute |
| `event_time` | First part of the sequence, `YYYY-MM-DDTHH:MM:SS` |
| `change_rank` | Tie-break when two changes share `event_time` |

AUTO CDC settings:

| Setting | Value |
| --- | --- |
| Keys | `product_id` |
| Sequence | `event_time`, then `change_rank` |
| Track history | `category_name`, `weight_g` |
| Stored as | SCD Type 2 |

A change that arrives late is inserted at its sequence. Versions do not overlap. The version with the greatest sequence stays open (`__END_AT` null). A change that does not alter `category_name` or `weight_g` does not open another version. Deletes are not applied in this phase.

Worked arrival order for one product:

| Arrival | Change | History after the event |
| --- | --- | --- |
| 1 | `audio` at 2018-06-01 | `[2018-06-01, open)` audio |
| 2 | `books` at 2018-01-01 | `[2018-01-01, 2018-06-01)` books, `[2018-06-01, open)` audio |
| 3 | `video` at 2018-03-01 | books until March, video until June, audio still open |

## Code

| Path | Role |
| --- | --- |
| `src/retailpulse/quality.py` | Rule predicates and the Spark SQL expectations |
| `src/retailpulse/cdc.py` | SCD Type 1 and Type 2 specification used by tests |
| `pipelines/retailpulse/silver/order_events.py` | Clean table, quarantine, expectations |
| `pipelines/retailpulse/silver/orders_current.py` | AUTO CDC SCD Type 1 |
| `pipelines/retailpulse/silver/products_history.py` | AUTO CDC SCD Type 2 |

`cdc.py` applies events in arrival order and orders them by sequence. The pipeline flow uses the same keys, sequence columns, and tracked columns. AUTO CDC is the runtime that enforces that specification on Databricks.

```bash
python -m pytest tests/unit/test_quality.py tests/unit/test_cdc.py
```
