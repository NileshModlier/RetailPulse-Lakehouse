"""Customer recency, frequency, monetary value, and RFM segment."""

from pyspark import pipelines as dp

from retailpulse.gold_sql import CUSTOMER_RFM_SQL


@dp.materialized_view(
    name="gold.customer_rfm",
    comment=(
        "One row per customer_unique_id. Recency is days since the latest "
        "purchase in the dataset. Score 5 is best. is_repeat is frequency >= 2."
    ),
)
def customer_rfm():
    return spark.sql(CUSTOMER_RFM_SQL)  # noqa: F821
