"""Silver order events: expectations, the clean table, and quarantine.

The file source is a JSON stream over M1 batches. It is not Auto Loader.
"""

from pyspark import pipelines as dp
from pyspark.sql import functions as F
from pyspark.sql.types import ArrayType, IntegerType, StringType, StructField, StructType

from retailpulse.quality import (
    EXPECTATIONS,
    clean_where_sql,
    failed_rules_sql,
    quarantine_where_sql,
)

_EVENT = StructType(
    [
        StructField("event_id", StringType(), True),
        StructField("order_id", StringType(), True),
        StructField("customer_id", StringType(), True),
        StructField("status", StringType(), True),
        StructField("status_rank", IntegerType(), True),
        StructField("purchase_ts", StringType(), True),
        StructField("event_time", StringType(), True),
        StructField("source", StringType(), True),
    ]
)

_BATCH = StructType(
    [
        StructField("batch_id", StringType(), True),
        StructField("source", StringType(), True),
        StructField("event_count", IntegerType(), True),
        StructField("events", ArrayType(_EVENT), True),
    ]
)


def _read_order_event_batches():
    path = spark.conf.get("retailpulse.order_events_path")  # noqa: F821
    return (
        spark.readStream.schema(_BATCH)  # noqa: F821
        .json(path)
        .select(F.explode(F.col("events")).alias("event"))
        .select("event.*")
    )


@dp.table(
    name="silver.order_events_clean",
    comment=(
        "Order events that pass valid_order_id, known_status, and sensible_time."
    ),
)
@dp.expect_all_or_drop(EXPECTATIONS)
def order_events_clean():
    return _read_order_event_batches().where(clean_where_sql())


@dp.table(
    name="silver.order_events_quarantine",
    comment="Order events rejected by the silver rules. failed_rules names each miss.",
)
@dp.expect_or_fail("quarantine_has_failed_rule", "size(failed_rules) > 0")
def order_events_quarantine():
    return (
        _read_order_event_batches()
        .where(quarantine_where_sql())
        .withColumn("failed_rules", F.expr(failed_rules_sql()))
    )
