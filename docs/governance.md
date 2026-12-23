# Governance

M4 protects customer geography. `gold.customer_geo` is one row per `customer_id`, with `customer_state` and `customer_zip_code_prefix`. A Unity Catalog row filter limits states. A column mask limits the ZIP prefix. Grants name three roles and nobody else.

The Python policy in `src/retailpulse/governance.py` is the specification. `resources/governance.functions.sql` and `resources/governance.access.sql` are the SQL that applies it. The pipeline cannot create the functions.

## Roles

| Role | States | ZIP prefix | `gold.customer_rfm` |
| --- | --- | --- | --- |
| Retail Admin | All | Clear, such as `01310` | Select |
| Analyst | All | First two characters, such as `01***` | Select |
| Regional Manager | States listed in `governance.principal_scope` | Clear inside those states | No select |
| Anyone else | No rows | `*****` if a value is evaluated | No select |

National gold tables (`daily_sales`, `seller_delivery`, `review_trend`, `product_price_history`) have no person id and no state. All three roles can select them. `customer_rfm` is person-level and has no state, so a Regional Manager is not granted it.

A missing role is a denial. The scripts do not grant `account users`.

## Row filter and column mask

`governance.allow_customer_state(customer_state)` is the row filter on `gold.customer_geo`. It returns true for Retail Admin and Analyst. It returns true for a Regional Manager only when `principal_scope` has that user, the role `regional_manager`, and the same state. Every other caller gets false, so the row is dropped.

`governance.mask_zip_prefix` is the mask on `customer_zip_code_prefix`. It also receives `customer_state`. Null stays null. A prefix of two characters or fewer becomes asterisks for an analyst. A longer prefix keeps the first two characters.

Both functions honor `is_account_group_member` and a row in `principal_scope`. `principal` must equal `current_user()`. Free Edition has no account API, so the table can carry a role when a group is not available. Grants still use the three group names. Create `retail_admin`, `analyst`, and `regional_manager` in the workspace, then add each person to one group.

## Restricted views

| View | Who it returns |
| --- | --- |
| `governance.customers_admin` | Retail Admin |
| `governance.customers_analyst` | Retail Admin and Analyst |
| `governance.customers_regional` | Regional Manager, assigned states only |

The views read `gold.customer_geo`, so the mask still runs as the invoker.

## PII tags

| Column | Tag |
| --- | --- |
| `gold.customer_geo.customer_zip_code_prefix` | `pii = zip_prefix` |
| `gold.customer_geo.customer_id` | `pii = identifier` |
| `gold.customer_geo.customer_unique_id` | `pii = identifier` |
| `gold.customer_rfm.customer_unique_id` | `pii = identifier` |

Genie stays on the aggregate gold tables. `customer_geo` is not in the Genie space.

## Apply

Run these in the RetailPulse catalog, in this order.

1. Deploy the bundle so the `governance` schema exists.
2. Run `resources/governance.functions.sql`. It records the current user as `retail_admin`. During a pipeline refresh, identity functions run as the pipeline owner. That admin row keeps every customer row in the refresh.
3. Update `retailpulse_medallion`. `gold.customer_geo` references the two functions.
4. Run `resources/governance.access.sql`. It sets the tags, creates the views, and grants the three roles.
5. Insert Regional Manager rows. `allowed_state` is the two-letter state, for example `SP`.

```sql
INSERT INTO governance.principal_scope (principal, role, allowed_state)
VALUES ('manager@example.com', 'regional_manager', 'SP');
```

Grant `USE CATALOG` on the workspace catalog to the same three groups. Customer landing files are JSON lines in `/Volumes/{catalog}/gold/customers` and may include `customer_state` and `customer_zip_code_prefix`.

`governance` is shared by the dev and prod targets. Destroying either target drops it, including `principal_scope`.
