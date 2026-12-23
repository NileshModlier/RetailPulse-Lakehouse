# AUTO CDC

**How RetailPulse builds the current order (SCD Type 1) and product history (SCD Type 2) with Lakeflow AUTO CDC, how out-of-order events are handled, and what has been proven so far**

> **Evidence boundary.** The two flows are **defined** in `pipelines/retailpulse/silver/`. Their intended behaviour is **specified** in `src/retailpulse/cdc.py` and covered by 8 unit tests that were **run** here. AUTO CDC itself only runs on Databricks, and the repository has no run, so the runtime behaviour is taken from Databricks documentation, not observed. `products_history` has **no input data** in this project: nothing produces product change files.

---

## 1. Why CDC on a snapshot dataset

Olist publishes each order once, with its current status and a few timestamps. The replay engine turns that snapshot into a change feed: one event per status the row can prove, with a stable id and a business time. From there, the problem looks like any CDC feed: apply inserts and updates in the right order, even when they arrive late.

```mermaid
flowchart LR
  S[Order snapshot row] -->|replay| E1[created 09:00]
  S --> E2[approved 09:15]
  S --> E3[shipped day 2]
  S --> E4[delivered day 6]
  E1 & E2 & E3 & E4 --> CL[silver.order_events_clean]
  CL -->|AUTO CDC SCD1<br/>keys order_id<br/>sequence event_time, status_rank| OC[silver.orders_current<br/>one row: delivered]
```

## 2. SCD Type 1: `silver.orders_current`

```python
dp.create_streaming_table(name="silver.orders_current", comment="...")

dp.create_auto_cdc_flow(
    target="silver.orders_current",
    source="silver.order_events_clean",
    keys=["order_id"],
    sequence_by=struct(col("event_time"), col("status_rank")),
    stored_as_scd_type="1",
)
```

| Setting | Value | Why |
| --- | --- | --- |
| Keys | `order_id` | One current row per order |
| Sequence | `struct(event_time, status_rank)` | Business time first. The rank breaks ties when two statuses share a timestamp |
| Columns | All 8 event fields | The winning event is the current state |
| Deletes | None | Orders aren't deleted in this feed |

Databricks documents that a struct in `sequence_by` orders by its first field, then the next on a tie, and that the sequencing is how out-of-order events are handled.

### Worked example

| Arrival | Event | `orders_current` after it |
| --- | --- | --- |
| 1 | `delivered` at 2018-01-06 10:00, rank 6 | `delivered` |
| 2 | `created` at 2018-01-01 09:00, rank 1 (late) | Still `delivered`: older sequence |
| 3 | `approved` at 2018-01-01 09:15, rank 2 (late) | Still `delivered` |
| 4 | `delivered` again (replayed) | Still one `delivered` row: same sequence, same values |

Tie-break: an invoiced order approved at 09:15 records `invoiced` at 09:15 as well. Both events share `event_time`, so rank decides: `invoiced` (3) beats `approved` (2). A canceled order records `canceled` (7) at its latest lower-ranked time and wins the same way.

`event_time` is a string. Sorting it works only because `sensible_time` guarantees the fixed `YYYY-MM-DDTHH:MM:SS` format before an event reaches the clean table. That's a dependency worth stating in an interview.

## 3. SCD Type 2: `silver.products_history`

```python
@dp.view(name="product_changes")
def product_changes():
    return spark.readStream.schema(_PRODUCT_CHANGE).json(path)

dp.create_streaming_table(name="silver.products_history", comment="...")

dp.create_auto_cdc_flow(
    target="silver.products_history",
    source="product_changes",
    keys=["product_id"],
    sequence_by=struct(col("event_time"), col("change_rank")),
    stored_as_scd_type="2",
    track_history_column_list=["category_name", "weight_g"],
)
```

| Setting | Value | Effect |
| --- | --- | --- |
| Keys | `product_id` | One history per product |
| Sequence | `struct(event_time, change_rank)` | Business time, then a tie-break rank |
| Tracked columns | `category_name`, `weight_g` | Only these open a new version |
| Deletes | Not applied in this phase | No tombstones |

### Late arrivals

| Arrival | Change | History after it |
| --- | --- | --- |
| 1 | `audio` at 2018-06-01 | `[2018-06-01, open)` audio |
| 2 | `books` at 2018-01-01 (late) | `[2018-01-01, 2018-06-01)` books · `[2018-06-01, open)` audio |
| 3 | `video` at 2018-03-01 (late) | books until March · video until June · audio still open |
| 4 | `audio` again at 2018-07-01 | No new version: tracked values unchanged |

The open version is always the one with the greatest sequence. Versions never overlap.

### The type of `__START_AT`

Databricks documents that `__START_AT` and `__END_AT` have the same data type as the `sequence_by` fields. Here that's a struct of `(event_time string, change_rank int)`, not a timestamp. A point-in-time join must compare `__START_AT.event_time` (and handle the rank), for example:

```sql
SELECT o.order_id, p.category_name
FROM silver.orders_current o
JOIN silver.products_history p
  ON p.product_id = :product
 AND p.__START_AT.event_time <= o.purchase_ts
 AND (p.__END_AT IS NULL OR o.purchase_ts < p.__END_AT.event_time)
```

If point-in-time joins matter, sequence by a real timestamp column and keep the rank only as a tie-break inside it (for example, timestamp plus milliseconds), or add a derived `valid_from` column in a downstream view.

## 4. Specification versus runtime

`src/retailpulse/cdc.py` re-implements both behaviours in plain Python, so tests can check outcomes without a workspace.

| Test (Run) | Proves in the specification |
| --- | --- |
| `scd_type1_keeps_the_latest_status_in_arrival_order` | The greatest sequence wins |
| `scd_type1_ignores_an_older_out_of_order_event` | A late older event doesn't roll back |
| `scd_type1_breaks_timestamp_ties_with_status_rank` | Rank decides ties |
| `scd_type1_same_sequence_is_idempotent` | Replays don't duplicate |
| `scd_type2_opens_and_closes_versions` | Versions and end markers |
| `scd_type2_inserts_out_of_order_history_without_moving_current` | Late history is inserted in place |
| `scd_type2_same_attributes_do_not_open_a_new_version` | Only tracked changes create versions |
| `cdc_keeps_keys_apart` | Keys don't leak into each other |

What the specification can't prove: that AUTO CDC on the `CURRENT` channel behaves identically, particularly for two events with an **equal** full sequence (the specification lets the later arrival replace the earlier). Running the same 8 scenarios through the real pipeline on a workspace, then comparing the tables with `cdc.py`'s output, would close this (F4).

## 5. Interaction with the daily full refresh

The job runs the pipeline with `full_refresh: true` because replay rewrites the same batch file names. Both AUTO CDC targets are therefore rebuilt from all files on every run:

- Out-of-order handling still matters inside a run, because files and rows aren't read in business-time order.
- No state carries between runs, so a change file deleted from the volume disappears from history at the next refresh.
- The SCD Type 2 table is only as durable as the volume behind it.

With incremental updates (unique file names, no full refresh), AUTO CDC would keep its state across runs and late events would be merged into existing history. That's the mode CDC is designed for ([MEDALLION_ARCHITECTURE](MEDALLION_ARCHITECTURE.md) §7).

## 6. Alternatives

| Option | Fit |
| --- | --- |
| `MERGE INTO` by hand | Needs explicit dedup, sequence comparison, and SCD2 interval maintenance. AUTO CDC replaces all of that, and Databricks positions it as the replacement for `MERGE INTO` in CDC |
| AUTO CDC FROM SNAPSHOT | Compares successive full snapshots and derives changes. It fits daily Olist exports, but it can't recover statuses that happened between two snapshots from timestamp columns, which the replay engine does |
| Window function "latest row" view | Fine for SCD1 reads, no history, recomputed every time |

## 7. Edge cases to raise in review

| Case | Today |
| --- | --- |
| Null sequence values | Impossible in clean, because `sensible_time` rejects null timestamps. Not guarded for product changes |
| Equal full sequence for different values | Specification: later arrival wins. Runtime: unverified |
| Deletes | Not modelled for orders or products |
| Status that moves backwards in rank but forwards in time | Time wins: sequence is time first |
| Clock skew between sources | Not applicable: one source system |

## 8. Findings

| ID | Severity | Finding |
| --- | --- | --- |
| F4 | High | AUTO CDC has never run for this project. Behaviour is specified and tested only in Python |
| F6 | Medium | Nothing produces product change files, so SCD Type 2 has no real input |
| F8 | Medium | Daily full refresh rebuilds both CDC targets, so no state survives between runs |
| F19 | Low | `__START_AT`/`__END_AT` are structs, which complicates point-in-time joins. No delete handling |
