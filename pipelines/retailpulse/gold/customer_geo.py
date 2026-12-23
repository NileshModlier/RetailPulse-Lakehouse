"""Customer geography with a state row filter and a ZIP prefix mask.

The Unity Catalog functions are created by resources/governance.functions.sql
before this dataset is published. A pipeline update cannot create them.
"""

from pyspark import pipelines as dp

from retailpulse.governance_sql import CUSTOMER_GEO_ROW_FILTER, CUSTOMER_GEO_SCHEMA

_CUSTOMER_GEO_SQL = """
SELECT DISTINCT
  customer_id,
  customer_unique_id,
  customer_state,
  customer_zip_code_prefix
FROM customers
WHERE customer_id IS NOT NULL
""".strip()


@dp.materialized_view(
    name="gold.customer_geo",
    comment=(
        "One row per customer_id. allow_customer_state hides other states. "
        "mask_zip_prefix hides the ZIP prefix from analysts and unknown users."
    ),
    schema=CUSTOMER_GEO_SCHEMA,
    row_filter=CUSTOMER_GEO_ROW_FILTER,
    table_properties={
        "retailpulse.pii.customer_zip_code_prefix": "zip_prefix",
        "retailpulse.pii.customer_unique_id": "identifier",
        "retailpulse.pii.customer_id": "identifier",
    },
)
@dp.expect_or_drop("customer_id_present", "customer_id IS NOT NULL")
def customer_geo():
    return spark.sql(_CUSTOMER_GEO_SQL)  # noqa: F821
