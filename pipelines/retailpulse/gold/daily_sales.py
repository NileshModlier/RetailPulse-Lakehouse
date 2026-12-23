"""Daily merchandise revenue. Freight is reported beside revenue, not inside it."""

from pyspark import pipelines as dp

from retailpulse.gold_sql import DAILY_SALES_SQL


@dp.materialized_view(
    name="gold.daily_sales",
    comment=(
        "One row per purchase date. Revenue is the sum of item price for "
        "orders that are not canceled or unavailable. Freight is separate."
    ),
)
def daily_sales():
    return spark.sql(DAILY_SALES_SQL)  # noqa: F821
