# Delivery

M5 runs RetailPulse as one Lakeflow job, `retailpulse_refresh`, and deploys that bundle from GitHub Actions. The job has three tasks. They run in order, so the run uses one task at a time. Free Edition allows five concurrent tasks and one pipeline.

## Task flow

| Order | Task | What it does |
| --- | --- | --- |
| 1 | `replay` | Reads `olist_orders_dataset.csv` and replaces JSON batches |
| 2 | `refresh_pipeline` | Full refresh of `retailpulse_medallion` |
| 3 | `checks` | Reconciliation, revenue validation, and known-quirk tracking |

The orders file lives at `/Volumes/{catalog}/silver/olist_orders/olist_orders_dataset.csv`. Replay writes `/Volumes/{catalog}/silver/order_events/batch_NNNNNN.json` and deletes the previous `batch_*.json` files first. The pipeline reads those batches as a stream. Rewriting the same file names does not move a checkpoint, so the pipeline task uses `full_refresh: true`.

`replay` does not use Auto Loader. The module is still `src/retailpulse/replay_events.py`. The job entry is `jobs/replay_task.py`.

Development mode pauses the daily trigger. Production leaves it active. `max_concurrent_runs` is 1.

## Checks

The check task reads `silver.order_events_clean`, `silver.order_events_quarantine`, `silver.orders_current`, `gold.daily_sales`, and the order-item files. It appends one row per check to `governance.check_results` with `checked_at`, `check_name`, `passed`, `observed`, and `expected`. A failed check still writes the row, then the task exits 1.

| Check | Passes when |
| --- | --- |
| `reconciliation` | Distinct `order_id` values in clean events equal `orders_current`, with one current row per order |
| `revenue_validation` | Each `daily_sales` day matches item `price`, excluding canceled and unavailable orders. `revenue + freight = gross_revenue`. Average order value is revenue divided by orders |
| `known_quirks` | Every odd status is a known quirk, and `no_invented_statuses` is 0 |

Revenue is item price. Freight is the column beside it.

### Known quirks

| Id | What the count means | Fails the check |
| --- | --- | --- |
| `cancelled_spelling` | Rows whose status is the British spelling `cancelled` | No |
| `missing_approval` | Orders with no `approved` event | No |
| `estimated_delivery_ignored` | Recorded as 0. A status named `estimated` is unknown | Unknown status fails |
| `no_invented_statuses` | Delivered orders that also have `invoiced` or `processing` | Yes, when the count is not 0 |
| `freight_excluded` | Saleable lines that carry freight | No |
| `canceled_excluded` | Current orders whose status is `canceled` or `unavailable` | No |

## GitHub Actions

`.github/workflows/ci.yml` runs `pytest` on every pull request and on every push to `main`. Python is 3.12.

A push to `main` then deploys the `prod` target when both of these are set on the repository:

| Name | Kind | Value |
| --- | --- | --- |
| `DATABRICKS_HOST` | Variable | Workspace URL, such as `https://dbc-xxxxxxxx-xxxx.cloud.databricks.com` |
| `DATABRICKS_TOKEN` | Secret | Workspace personal access token |

Free Edition has no service principal and no account API. The workflow skips the deploy step when either value is missing, and the test job still has to pass. The deploy commands are `databricks bundle validate --target prod` and `databricks bundle deploy --target prod`.

```bash
python -m pytest tests/unit/test_delivery.py
```
