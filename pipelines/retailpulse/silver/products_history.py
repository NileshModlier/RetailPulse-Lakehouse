"""SCD Type 2 product history, applied with AUTO CDC.

History follows event_time, then change_rank, including events that arrive
out of order. The open version is the one with the greatest sequence.
"""

from pyspark import pipelines as dp
from pyspark.sql.functions import col, struct
from pyspark.sql.types import IntegerType, LongType, StringType, StructField, StructType

from retailpulse.cdc import (
    PRODUCTS_HISTORY_KEY,
    PRODUCTS_HISTORY_SEQUENCE,
    PRODUCTS_HISTORY_TRACKED,
)

_PRODUCT_CHANGE = StructType(
    [
        StructField("product_id", StringType(), True),
        StructField("category_name", StringType(), True),
        StructField("weight_g", LongType(), True),
        StructField("event_time", StringType(), True),
        StructField("change_rank", IntegerType(), True),
    ]
)


@dp.view(name="product_changes")
def product_changes():
    path = spark.conf.get("retailpulse.product_changes_path")  # noqa: F821
    return spark.readStream.schema(_PRODUCT_CHANGE).json(path)  # noqa: F821


dp.create_streaming_table(
    name="silver.products_history",
    comment=(
        "Product attribute history. AUTO CDC SCD Type 2 tracks category_name "
        "and weight_g. __END_AT is null on the current version."
    ),
)

dp.create_auto_cdc_flow(
    target="silver.products_history",
    source="product_changes",
    keys=list(PRODUCTS_HISTORY_KEY),
    sequence_by=struct(*[col(field) for field in PRODUCTS_HISTORY_SEQUENCE]),
    stored_as_scd_type="2",
    track_history_column_list=list(PRODUCTS_HISTORY_TRACKED),
)
