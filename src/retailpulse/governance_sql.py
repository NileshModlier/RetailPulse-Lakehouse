"""Unity Catalog SQL for the RetailPulse access policy.

The functions cannot be created inside the Lakeflow pipeline. Apply
``FUNCTIONS_SQL`` before the pipeline update, then ``ACCESS_SQL`` after
``gold.customer_geo`` exists. Both strings are the files under ``resources/``.
"""

from retailpulse.governance import REDACTED_ZIP, ROLES

CUSTOMER_GEO_ROW_FILTER = "ROW FILTER governance.allow_customer_state ON (customer_state)"
CUSTOMER_GEO_SCHEMA = """
customer_id STRING COMMENT 'Order-level customer id',
customer_unique_id STRING COMMENT 'Person id across orders',
customer_state STRING COMMENT 'State used by the row filter',
customer_zip_code_prefix STRING
  MASK governance.mask_zip_prefix USING COLUMNS (customer_state)
  COMMENT 'ZIP prefix. Analysts see the first two characters.'
""".strip()


def _scope(predicate: str) -> str:
    return (
        "EXISTS (\n"
        "      SELECT 1\n"
        "      FROM governance.principal_scope AS scope\n"
        "      WHERE scope.principal = current_user()\n"
        f"        AND {predicate}\n"
        "    )"
    )


_ADMIN_SCOPE = _scope("scope.role = 'retail_admin'")
_ANALYST_SCOPE = _scope("scope.role = 'analyst'")
_ADMIN = f"is_account_group_member('retail_admin') OR {_ADMIN_SCOPE}"
_ANALYST = f"is_account_group_member('analyst') OR {_ANALYST_SCOPE}"
_REGIONAL_STATE = _scope(
    "scope.role = 'regional_manager'\n"
    "        AND upper(scope.allowed_state) = upper(customer_state)"
)
_PARTIAL = (
    "CASE\n"
    "        WHEN length(zip_prefix) <= 2 THEN repeat('*', length(zip_prefix))\n"
    "        ELSE concat(substr(zip_prefix, 1, 2), repeat('*', length(zip_prefix) - 2))\n"
    "      END"
)

FUNCTIONS_SQL = f"""-- RetailPulse row filter, ZIP mask, and the state assignment table.
-- Run in the RetailPulse catalog before the pipeline publishes gold.customer_geo.
-- The pipeline cannot create these functions.
--
-- Identity functions run as the pipeline owner during a refresh. This script
-- records the current user as retail_admin so that refresh keeps every row.
-- At query time the same functions run as the invoker.
--
-- Groups: retail_admin, analyst, regional_manager.
-- Free Edition has no account API, so principal_scope can carry the same roles.
-- principal must equal current_user(). A regional_manager row needs a state.

CREATE TABLE IF NOT EXISTS governance.principal_scope (
  principal STRING NOT NULL COMMENT 'Workspace user, compared with current_user()',
  role STRING NOT NULL COMMENT 'retail_admin, analyst, or regional_manager',
  allowed_state STRING COMMENT 'Required for regional_manager. Null for the other roles'
) COMMENT 'Who can see customer geography. Empty of a role means deny.';

INSERT INTO governance.principal_scope (principal, role, allowed_state)
SELECT current_user(), 'retail_admin', CAST(NULL AS STRING)
WHERE NOT EXISTS (
  SELECT 1
  FROM governance.principal_scope
  WHERE principal = current_user()
    AND role = 'retail_admin'
);

CREATE OR REPLACE FUNCTION governance.allow_customer_state(customer_state STRING)
RETURNS BOOLEAN
COMMENT 'All states for admin and analyst. Assigned states for a regional manager.'
RETURN
  {_ADMIN}
  OR {_ANALYST}
  OR {_REGIONAL_STATE};

CREATE OR REPLACE FUNCTION governance.mask_zip_prefix(
  zip_prefix STRING,
  customer_state STRING
)
RETURNS STRING
COMMENT 'Clear prefix for admin and an assigned manager. Else masked or {REDACTED_ZIP}.'
RETURN CASE
  WHEN zip_prefix IS NULL THEN NULL
  WHEN {_ADMIN} THEN zip_prefix
  WHEN {_REGIONAL_STATE} THEN zip_prefix
  WHEN {_ANALYST}
    OR is_account_group_member('regional_manager')
    OR {_scope("scope.role = 'regional_manager'")}
    THEN {_PARTIAL}
  ELSE '{REDACTED_ZIP}'
END;
"""

_TAGS = "\n".join(
    "ALTER TABLE gold.customer_geo ALTER COLUMN "
    f"{column} SET TAGS ('pii' = '{tag}');"
    for column, tag in (
        ("customer_zip_code_prefix", "zip_prefix"),
        ("customer_unique_id", "identifier"),
        ("customer_id", "identifier"),
    )
)
_TAGS += (
    "\nALTER TABLE gold.customer_rfm ALTER COLUMN "
    "customer_unique_id SET TAGS ('pii' = 'identifier');"
)


def _grants() -> str:
    lines: list[str] = []
    for role in ROLES:
        lines.append(f"GRANT USE SCHEMA ON SCHEMA gold TO `{role}`;")
        lines.append(f"GRANT USE SCHEMA ON SCHEMA governance TO `{role}`;")
        lines.append(
            f"GRANT EXECUTE ON FUNCTION governance.allow_customer_state TO `{role}`;"
        )
        lines.append(f"GRANT EXECUTE ON FUNCTION governance.mask_zip_prefix TO `{role}`;")
        for table in (
            "daily_sales",
            "seller_delivery",
            "review_trend",
            "product_price_history",
            "customer_geo",
        ):
            lines.append(f"GRANT SELECT ON TABLE gold.{table} TO `{role}`;")
    lines.append("GRANT SELECT ON TABLE gold.customer_rfm TO `retail_admin`;")
    lines.append("GRANT SELECT ON TABLE gold.customer_rfm TO `analyst`;")
    lines.append("GRANT SELECT ON TABLE governance.principal_scope TO `retail_admin`;")
    lines.append("GRANT SELECT ON VIEW governance.customers_admin TO `retail_admin`;")
    lines.append("GRANT SELECT ON VIEW governance.customers_analyst TO `retail_admin`;")
    lines.append("GRANT SELECT ON VIEW governance.customers_analyst TO `analyst`;")
    lines.append(
        "GRANT SELECT ON VIEW governance.customers_regional TO `regional_manager`;"
    )
    return "\n".join(lines)


ACCESS_SQL = f"""-- Tags, restricted views, and grants. Run after gold.customer_geo exists.
-- Only retail_admin, analyst, and regional_manager receive privileges.
-- customer_rfm stays with admin and analyst. It has no state to filter.
-- Grant USE CATALOG on the workspace catalog to the same three groups.

{_TAGS}

CREATE OR REPLACE VIEW governance.customers_admin
COMMENT 'Retail admins. The ZIP mask still follows the invoker.'
AS
SELECT
  customer_id,
  customer_unique_id,
  customer_state,
  customer_zip_code_prefix
FROM gold.customer_geo
WHERE {_ADMIN};

CREATE OR REPLACE VIEW governance.customers_analyst
COMMENT 'Analysts and admins. Analysts see a masked ZIP prefix.'
AS
SELECT
  customer_id,
  customer_unique_id,
  customer_state,
  customer_zip_code_prefix
FROM gold.customer_geo
WHERE {_ADMIN}
  OR {_ANALYST};

CREATE OR REPLACE VIEW governance.customers_regional
COMMENT 'Regional managers, limited to states in principal_scope.'
AS
SELECT
  customer_id,
  customer_unique_id,
  customer_state,
  customer_zip_code_prefix
FROM gold.customer_geo
WHERE {_REGIONAL_STATE};

{_grants()}
"""
