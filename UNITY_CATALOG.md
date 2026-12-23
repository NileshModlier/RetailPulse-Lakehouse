# Unity Catalog

**The namespace RetailPulse creates, who owns each object, how volumes, functions, tags, and grants fit together, and where dev and prod collide**

> **Evidence boundary.** Objects and grants are read from `resources/*.yml`, `resources/governance.*.sql`, and the pipeline code. They're **defined**; none has been created on a workspace as far as the repository shows. The policy's intended behaviour is **specified** in `src/retailpulse/governance.py` with 10 unit tests (Run). Platform behaviour is cited from Databricks documentation checked on 29 November 2026. The target is Databricks Free Edition: one metastore, one workspace, no account console.

---

## 1. Namespace

```text
{catalog}                                  existing catalog, default "main" (the bundle can't create catalogs)
├── {user}_retailpulse  |  retailpulse     target default schema (dev | prod). Holds no datasets today
├── silver                                 shared by both targets
│   ├── order_events_clean                 streaming table      (pipeline)
│   ├── order_events_quarantine            streaming table      (pipeline)
│   ├── orders_current                     AUTO CDC SCD1        (pipeline)
│   ├── products_history                   AUTO CDC SCD2        (pipeline)
│   └── volumes: olist_orders, order_events, product_changes
├── gold                                   shared by both targets
│   ├── daily_sales, seller_delivery, customer_rfm,
│   │   review_trend, product_price_history  materialized views (pipeline)
│   ├── customer_geo                       materialized view with row filter and mask (pipeline)
│   └── volumes: order_items, order_reviews, customers, delivery_promises
└── governance                             shared by both targets
    ├── principal_scope                    table      (SQL script)
    ├── allow_customer_state               function   (SQL script)
    ├── mask_zip_prefix                    function   (SQL script)
    ├── customers_admin / _analyst / _regional   views (SQL script)
    └── check_results                      table      (created by the job's first write)
```

## 2. Who creates what

| Object | Created by | Deploy order |
| --- | --- | --- |
| Four schemas, seven volumes | Bundle (`retailpulse.schema.yml`, `*.volume.yml`) | 1 |
| `principal_scope`, two functions | `governance.functions.sql`, run by hand | 2: before the pipeline publishes `customer_geo`, because the pipeline can't create functions |
| Silver and gold datasets | Pipeline update | 3 |
| Tags, three views, grants | `governance.access.sql`, run by hand | 4: after `customer_geo` exists |
| `check_results` | Checks task, `saveAsTable` in append mode | First job run |
| Genie agent, four dashboards | Bundle | 1, but empty until gold exists |

The ordering is documented in the repository and enforced by nobody: steps 2 and 4 are manual. A missed step 2 fails the pipeline update. A missed step 4 leaves `customer_geo` and every gold table without grants, so only owners can read them.

## 3. Volumes

All seven are **managed** volumes with no `storage_location`, because Free Edition doesn't allow custom workspace storage locations. Unity Catalog places them under the schema's managed location.

| Volume | Holds | Read by |
| --- | --- | --- |
| `silver.olist_orders` | The orders CSV | Replay task |
| `silver.order_events` | Replay batches `batch_NNNNNN.json` | Clean and quarantine streams |
| `silver.product_changes` | Product change JSON lines | SCD Type 2 flow |
| `gold.order_items`, `order_reviews`, `customers`, `delivery_promises` | JSON lines | Gold views, checks task |

Nothing grants `READ VOLUME` to the three roles, which is right: people read published tables, not files. Customer geography sits in `gold.customers` as raw files, so the volume holds the same unmasked data that `customer_geo` protects. Only owners can read it today. Keep it that way, and consider moving raw inputs out of the `gold` schema, so a future `GRANT ... ON SCHEMA gold` can't expose them.

## 4. Functions, filter, and mask

| Function | Used as | Rule |
| --- | --- | --- |
| `allow_customer_state(customer_state)` | Row filter on `gold.customer_geo` | True for admin and analyst. True for a regional manager whose `principal_scope` row matches the state. False for everyone else |
| `mask_zip_prefix(zip_prefix, customer_state)` | Mask on `customer_zip_code_prefix` | Clear for admin and an assigned manager. First two characters for analyst and an unassigned manager. `*****` for everyone else. Null stays null |

The pipeline attaches both when it publishes the view:

```python
@dp.materialized_view(
    name="gold.customer_geo",
    schema=CUSTOMER_GEO_SCHEMA,          # ... customer_zip_code_prefix STRING MASK governance.mask_zip_prefix USING COLUMNS (customer_state)
    row_filter="ROW FILTER governance.allow_customer_state ON (customer_state)",
)
```

Databricks documents that filters run with the definer's rights except for functions that check user context, such as `IS_ACCOUNT_GROUP_MEMBER`, which run as the invoker. Both functions also read `principal_scope`, so each one decides by both group membership and that table.

## 5. Tags

| Column | Tag `pii` |
| --- | --- |
| `gold.customer_geo.customer_zip_code_prefix` | `zip_prefix` |
| `gold.customer_geo.customer_id` | `identifier` |
| `gold.customer_geo.customer_unique_id` | `identifier` |
| `gold.customer_rfm.customer_unique_id` | `identifier` |

The pipeline also sets `retailpulse.pii.*` **table properties** on `customer_geo`. Those aren't Unity Catalog tags. They're a fallback that travels with the table definition. The real tags are applied afterwards with `ALTER TABLE ... ALTER COLUMN ... SET TAGS`. Whether those tags survive the daily full refresh of a pipeline-owned view wasn't checked. Verify it after the first two runs (F12).

## 6. Grants

| Privilege | `retail_admin` | `analyst` | `regional_manager` |
| --- | :---: | :---: | :---: |
| `USE CATALOG` | Manual step | Manual step | Manual step |
| `USE SCHEMA gold`, `governance` | ✓ | ✓ | ✓ |
| `EXECUTE` on both functions | ✓ | ✓ | ✓ |
| `SELECT` on 4 national gold views | ✓ | ✓ | ✓ |
| `SELECT gold.customer_geo` (filtered and masked) | ✓ | ✓ | ✓ |
| `SELECT gold.customer_rfm` | ✓ | ✓ | ✗ (person-level, no state to filter) |
| `SELECT governance.principal_scope` | ✓ | ✗ | ✗ |
| `SELECT` restricted views | admin, analyst views | analyst view | regional view |
| Anything in `silver` | ✗ | ✗ | ✗ |

The grants never name `account users`, so a principal outside the three groups gets nothing. That's deny by default enforced twice: once by the grants and once by the functions.

## 7. Lineage

Because every published dataset is defined in one pipeline and read through Unity Catalog names, Unity Catalog can record lineage from the volumes through silver to gold, and from gold to the dashboards and Genie queries. The gold input views read volume **paths** (`spark.read.json(path)`) rather than tables, so lineage starts at the volume, not at a table. A bronze layer with Auto Loader would give each input a table identity (F7).

## 8. Dev and prod share three schemas (F3)

| Fact | Source |
| --- | --- |
| Both targets publish `silver.*` and `gold.*` by fully qualified name, so `var.schema` doesn't separate them | Pipeline code |
| `silver`, `gold`, and `governance` are defined in the bundle for both targets | `retailpulse.schema.yml` |
| "Destroying either target drops those schemas", including `principal_scope` | `docs/architecture.md`, `docs/governance.md` |
| Each target deploys its own pipeline (`dev` is name-prefixed) that defines the same table names | Bundle and pipeline code |

Consequences: `databricks bundle destroy --target dev` would drop production's silver, gold, and access table. A developer running the `dev` pipeline either conflicts with production's pipeline over table ownership or rebuilds production's tables from the same volumes. Databricks documents tables as belonging to one pipeline at a time (moving a table between pipelines is a documented procedure), so expect a conflict. Verify before deploying both targets.

**Fix:** make layer schemas target-specific, for example `${var.schema_prefix}silver`, set to `{user}_` in `dev` and empty in `prod`. Then pass the prefix into the pipeline configuration and build table names from it. Never let `dev` define a schema that `prod` uses.

## 9. Findings

| ID | Severity | Finding |
| --- | --- | --- |
| F3 | High | `dev` and `prod` share `silver`, `gold`, and `governance`. Destroying `dev` drops production data and the access table |
| F12 | Medium | Group and identity behaviour, refresh-time filter identity, and tag persistence are documented assumptions, not observed |
| F15 | Low | `check_results` is created implicitly, outside the bundle and contract |
