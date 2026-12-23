# Runbook

**First deployment in the right order, the daily run, and what to do when each part fails**

> **Evidence boundary.** Steps are assembled from the repository's README, `docs/governance.md`, `docs/delivery.md`, and the resource files. **None of them has been carried out** for this review, and the repository shows no record of a deployment. Steps marked ⚠ work around findings from this review. Commands are for the Databricks CLI 0.283.0 or newer, the version the README requires.

---

## 1. Before you start

| Need | Detail |
| --- | --- |
| Workspace | Databricks Free Edition. Copy its URL |
| Catalog | An existing Unity Catalog catalog. Default `main` |
| SQL warehouse | The one 2X-Small warehouse. Copy its id into `warehouse_id` |
| CLI | `databricks -v` shows 0.283.0 or newer. `databricks auth login --host <url>`, profile `DEFAULT` |
| Local | Python 3.12 and `uv`. `uv sync && uv run pytest` passes (54 tests) |
| Data | The Olist orders CSV, and the items, reviews, and customers files converted to JSON lines |

⚠ **Read F3 first.** `dev` and `prod` share the `silver`, `gold`, and `governance` schemas. Deploy only one target to a workspace until the schemas are separated, and never run `bundle destroy` on a workspace that holds data you want to keep.

## 2. First deployment

| Step | Action | Check |
| ---: | --- | --- |
| 1 | Set `workspace_host` and `warehouse_id` in `databricks.yml`, or pass `--var` | `databricks bundle validate --target dev` succeeds |
| 2 | `databricks bundle deploy --target dev` | Schemas `silver`, `gold`, `governance`, and `{user}_retailpulse` exist. Seven volumes exist |
| 3 | Create workspace groups `retail_admin`, `analyst`, `regional_manager`. Add each person to one | Groups listed in the admin settings |
| 4 | In the SQL editor, with the catalog selected, run `resources/governance.functions.sql` | `principal_scope` has one `retail_admin` row for you. Two functions exist |
| 5 | Land inputs (§3) | Files listed in each volume |
| 6 | `databricks bundle run retailpulse_refresh --target dev` | Three tasks succeed (see §5 if `checks` fails) |
| 7 | Run `resources/governance.access.sql` | Tags on four columns, three views, grants |
| 8 | `GRANT USE CATALOG ON CATALOG main TO` each of the three groups | — |
| 9 | Add regional managers: `INSERT INTO governance.principal_scope VALUES ('manager@example.com', 'regional_manager', 'SP')` | — |
| 10 | Access test: one user per role runs `SELECT customer_state, customer_zip_code_prefix FROM gold.customer_geo LIMIT 5` | Admin: clear. Analyst: `01***`. Manager: own state only. Others: permission error |
| 11 | Open the Genie agent and ask each sample question | Answers use the trusted SQL |

## 3. Landing inputs

```bash
databricks fs cp olist_orders_dataset.csv dbfs:/Volumes/main/silver/olist_orders/olist_orders_dataset.csv
databricks fs cp order_items.jsonl        dbfs:/Volumes/main/gold/order_items/
databricks fs cp order_reviews.jsonl      dbfs:/Volumes/main/gold/order_reviews/
databricks fs cp customers.jsonl          dbfs:/Volumes/main/gold/customers/
databricks fs cp delivery_promises.jsonl  dbfs:/Volumes/main/gold/delivery_promises/
```

⚠ **Format rules the code needs but the docs don't state (F2, F6):**

| File | Rule |
| --- | --- |
| `delivery_promises` | `estimated_delivery_ts` as `YYYY-MM-DDTHH:MM:SS` (with a `T`). Olist's `2017-10-18 00:00:00` breaks the delivery KPIs |
| `order_reviews` | `review_creation_date` as `YYYY-MM-DDTHH:MM:SS`. Date-only values work only with ANSI mode off |
| `customers` | Keep `customer_zip_code_prefix` as a string, so leading zeros survive |
| `product_changes` | Optional. Nothing produces it. Without files, `products_history` is empty |

## 4. Daily operation

| Time | What happens | Look at |
| --- | --- | --- |
| Daily trigger (`prod` only) | `replay` → `refresh_pipeline` (full refresh) → `checks` | Job run status |
| After the run | Three rows appended to `governance.check_results` | `SELECT * FROM governance.check_results ORDER BY checked_at DESC LIMIT 3` |
| Weekly | Quarantine by rule, run durations | Queries in [OBSERVABILITY](OBSERVABILITY.md) §4 |

The job has no failure notifications (F10). Until they're added, someone has to look.

## 5. Playbooks

### Checks task fails: `revenue_validation` says "average order value"

Expected on real data until F1 is fixed. The SQL averages `DOUBLE` prices and rounds a few cents differently from the specification. Fix `gold_sql.py`: sum `CAST(i.price AS DECIMAL(18, 2))` in `average_order_value` and `average_price`. Redeploy and rerun. This fix was verified locally (0 differences, check passes).

### Checks task fails: `revenue_validation` says "daily revenue does not match"

Gold revenue disagrees with the item files. Check that nobody changed the item files between the pipeline task and the checks task. Then recompute one failing day by hand: sum `price` from the item files joined to `orders_current`, excluding `canceled` and `unavailable`. Rerun the job once the cause is clear.

### Checks task fails: `reconciliation`

Clean orders and current orders differ, or an order has two current rows. That points to an AUTO CDC problem. Query the duplicate `order_id`s in `orders_current` and their events in clean. Capture the details before rerunning, because the next full refresh rebuilds the tables.

### Checks task fails: `known_quirks`

An unknown status appeared, or a delivered order gained `invoiced` or `processing`. Find it with `SELECT status, COUNT(*) FROM silver.order_events_clean GROUP BY status` and the same on quarantine. An unknown status means the source changed: update `STATUS_RANK` and the contract together.

### Pipeline update fails with `CANNOT_PARSE_TIMESTAMP`

A date in a gold input or an event isn't `YYYY-MM-DDTHH:MM:SS`, and ANSI mode is on (F2). Find the file and fix its format. The lasting fix is `try_to_timestamp` in the SQL.

### Pipeline update fails on `gold.customer_geo` (function not found)

Step 4 wasn't run, or was run in a different catalog. Run `governance.functions.sql` in the RetailPulse catalog and rerun.

### Pipeline update fails with `quarantine_has_failed_rule`

A quarantined row had no failed rule. That means the clean and quarantine predicates disagree, which should be impossible. Don't work around it: compare `clean_where_sql()` and `failed_rules_sql()` for the row and fix the code.

### Pipeline fails with a table ownership or "already exists" error

Both targets' pipelines define the same `silver` and `gold` tables (F3). Keep one target deployed. Remove the other target's pipeline from the workspace without destroying the shared schemas.

### Replay fails: "Orders file not found"

The CSV isn't at `/Volumes/{catalog}/silver/olist_orders/olist_orders_dataset.csv`. Copy it there and rerun. Note that replay deletes old batches before writing new ones, so a replay that fails partway leaves an incomplete set until the next successful run (F16).

### Compute stopped for the day

Free Edition shuts compute down for the rest of the day when the quota is exceeded. Data is kept. Rerun the job the next day. Reduce work by fixing F8 (incremental updates).

### Genie gives a wrong number

Copy the SQL Genie generated. If it used an average of rates, missing a filter, or added freight, add the question and its correct SQL as a trusted example and as two benchmark phrasings. Re-run the benchmarks ([GENIE_AGENT](GENIE_AGENT.md) §5).

### A user sees no rows in `customer_geo`

Check, in order: the user's group, `USE CATALOG` and `USE SCHEMA` grants, `SELECT` on `customer_geo`, and for a regional manager a `principal_scope` row with the right two-letter state. If groups don't seem to work, add a `principal_scope` row for the role, because `is_account_group_member` may not see workspace groups on Free Edition (F12).

### Offboarding

Remove the user from the group and delete their `principal_scope` rows. Both grant access.

### Rotating the CI token

Create a new personal access token, update the `DATABRICKS_TOKEN` secret, run the workflow with `workflow_dispatch`, then revoke the old token.

## 6. Rollback

| What | How |
| --- | --- |
| Code or configuration | Redeploy the previous commit. The next run rebuilds every table from the volumes |
| Bad input files | Replace the files in the volume, rerun the job |
| Access policy | Re-run `governance.functions.sql` and `governance.access.sql` from the previous commit |
| `principal_scope` | No automatic backup. Export it before any deploy: `CREATE TABLE governance.principal_scope_backup AS SELECT * FROM governance.principal_scope` |

## 7. Never

- `databricks bundle destroy --target dev` on a workspace where `prod` holds data (F3).
- Grant `READ VOLUME` on the `gold` volumes. They hold unmasked customer geography.
- Add `account users` to any grant.
- Edit batch files in place. Replay owns them.
