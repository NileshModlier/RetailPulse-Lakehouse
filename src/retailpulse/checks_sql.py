"""Spark SQL the check task uses to read published tables.

The catalog name is interpolated only after it passes ``CATALOG_NAME``.
Order items stay a file read. They are not a published table.
"""

import re

CATALOG_NAME = re.compile(r"^[A-Za-z0-9_]+$")

CLEAN_EVENTS_SQL = """
SELECT order_id, status
FROM {catalog}.silver.order_events_clean
""".strip()

QUARANTINE_SQL = """
SELECT status
FROM {catalog}.silver.order_events_quarantine
""".strip()

CURRENT_ORDERS_SQL = """
SELECT order_id, status, purchase_ts
FROM {catalog}.silver.orders_current
""".strip()

DAILY_SALES_SQL = """
SELECT
  sale_date,
  revenue,
  freight,
  gross_revenue,
  orders,
  average_order_value
FROM {catalog}.gold.daily_sales
""".strip()


def sql_for(template: str, catalog: str) -> str:
    """Fill ``{catalog}``. Rejects anything that is not a catalog identifier."""

    if CATALOG_NAME.fullmatch(catalog) is None:
        raise ValueError(f"catalog must be an identifier, got {catalog!r}")
    return template.format(catalog=catalog)
