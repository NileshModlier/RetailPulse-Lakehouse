# Replay engine

M1 turns `olist_orders_dataset` into a replayable status stream. One orders row is a snapshot. The engine expands that snapshot into the status events the row records, sorts them, and writes JSON batches.

This step is local Python in `src/retailpulse/events.py` and `src/retailpulse/replay_events.py`. It does not use Auto Loader or Lakeflow, and it does not publish Unity Catalog tables.

## Input

CSV export of the Olist orders table, typically `olist_orders_dataset.csv`, from the public Brazilian E-Commerce dataset.

| Column | Use |
| --- | --- |
| `order_id` | Required. Part of `event_id` |
| `customer_id` | Required. Copied onto every event for that order |
| `order_status` | Required. Current status. Always emitted |
| `order_purchase_timestamp` | Required. `purchase_ts` on every event, and the `created` event time |
| `order_approved_at` | `approved` event when present |
| `order_delivered_carrier_date` | `shipped` event when present |
| `order_delivered_customer_date` | `delivered` event when present |
| `order_estimated_delivery_date` | Ignored. It is a promise, not a status that occurred |

Blank, `null`, `none`, and `nan` are missing values. The British spelling `cancelled` is read as `canceled`, which is the spelling Olist stores.

## Event contract

One event is one status of one order. Fields are written in this order.

| Field | Meaning |
| --- | --- |
| `event_id` | UUID5 of `{order_id}:{status}` under namespace `6f9c2a4e-1b7d-4e8a-9c3f-5d2b8a7e4c10` |
| `order_id` | Source order |
| `customer_id` | Source customer |
| `status` | Status name from the rank table |
| `status_rank` | Integer rank |
| `purchase_ts` | Purchase timestamp, `YYYY-MM-DDTHH:MM:SS` |
| `event_time` | When this status is known to have happened, same timestamp format |
| `source` | Always `olist_orders_dataset` |

`event_id` depends only on `order_id` and `status`. Replaying the same row produces the same id.

## Status rank

| Rank | Status | Evidence |
| --- | --- | --- |
| 1 | `created` | `order_purchase_timestamp` |
| 2 | `approved` | `order_approved_at` |
| 3 | `invoiced` | Current `order_status` |
| 4 | `processing` | Current `order_status` |
| 5 | `shipped` | `order_delivered_carrier_date` |
| 6 | `delivered` | `order_delivered_customer_date` |
| 7 | `canceled` | Current `order_status` |
| 8 | `unavailable` | Current `order_status` |

Emission rules:

- `created` is emitted for every order, at the purchase timestamp.
- `approved`, `shipped`, and `delivered` are emitted only when their timestamp column is present. A missing approval time does not create an `approved` event.
- The current `order_status` is emitted even when it has no column of its own. `invoiced`, `processing`, `canceled`, and `unavailable` work this way.
- That status-only event uses the latest `event_time` among statuses with a lower rank. An invoiced order approved at 09:15 records `invoiced` at 09:15. A canceled order with no carrier or delivery timestamp records `canceled` at the approval time, or at the purchase time when approval is also missing.
- Intermediate statuses are not invented. A delivered order does not gain `invoiced` or `processing` events unless that is its current status, which it is not.
- Timestamps are truncated to whole seconds.

Events for a single order are ordered by `status_rank`. The replay stream across orders is ordered by `event_time`, then `status_rank`, then `order_id`.

## Worked rows

| Order | Timestamps present | Events |
| --- | --- | --- |
| Delivered | Purchase, approval, carrier, customer delivery | `created`, `approved`, `shipped`, `delivered` |
| Canceled | Purchase, approval | `created`, `approved`, `canceled` |
| Invoiced | Purchase, approval | `created`, `approved`, `invoiced` |
| Delivered, approval missing | Purchase, carrier, customer delivery | `created`, `shipped`, `delivered` |

## JSON batches

`replay_events.py` writes a directory of documents:

```text
batches/batch_000001.json
batches/batch_000002.json
```

```json
{
  "batch_id": "000001",
  "source": "olist_orders_dataset",
  "event_count": 1000,
  "events": []
}
```

The default batch size is 1000 events. Batch 1 holds the earliest events. An empty input writes no files.

## Run

From the repository root, with `src` on `PYTHONPATH` or the package installed:

```bash
python -m retailpulse.replay_events --input path/to/olist_orders_dataset.csv --output batches
```

`--batch-size` overrides the default of 1000.

The refresh job runs this module from `jobs/replay_task.py`. It clears `batch_*.json` in the output directory, then writes the new snapshot. The daily pipeline update is a full refresh so the replaced files are read again.

```bash
python -m pytest tests/unit/test_events.py tests/unit/test_replay_events.py
```
