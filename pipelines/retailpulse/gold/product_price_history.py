"""Observed selling price by product and day."""

from pyspark import pipelines as dp

from retailpulse.gold_sql import PRODUCT_PRICE_HISTORY_SQL


@dp.materialized_view(
    name="gold.product_price_history",
    comment=(
        "One row per product and purchase date. average_price is the mean "
        "item price charged that day. Canceled and unavailable orders are excluded."
    ),
)
def product_price_history():
    return spark.sql(PRODUCT_PRICE_HISTORY_SQL)  # noqa: F821
