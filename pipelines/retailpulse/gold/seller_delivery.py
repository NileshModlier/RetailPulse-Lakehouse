"""Seller on-time rate and late share for delivered orders."""

from pyspark import pipelines as dp

from retailpulse.gold_sql import SELLER_DELIVERY_SQL


@dp.materialized_view(
    name="gold.seller_delivery",
    comment=(
        "One row per seller. A delivered order is on time when the delivery "
        "date is on or before the estimated delivery date. Each order counts "
        "once per seller."
    ),
)
def seller_delivery():
    return spark.sql(SELLER_DELIVERY_SQL)  # noqa: F821
