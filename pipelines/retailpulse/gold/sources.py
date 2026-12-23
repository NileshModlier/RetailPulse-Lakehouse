"""Batch inputs for the gold materialized views.

JSON lines, one object per line. These views are pipeline inputs. They are
not published as gold tables.
"""

from pyspark import pipelines as dp
from pyspark.sql.types import (
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
)

_ORDER_ITEMS = StructType(
    [
        StructField("order_id", StringType(), True),
        StructField("order_item_id", IntegerType(), True),
        StructField("product_id", StringType(), True),
        StructField("seller_id", StringType(), True),
        StructField("price", DoubleType(), True),
        StructField("freight_value", DoubleType(), True),
    ]
)
_REVIEWS = StructType(
    [
        StructField("review_id", StringType(), True),
        StructField("order_id", StringType(), True),
        StructField("review_score", IntegerType(), True),
        StructField("review_creation_date", StringType(), True),
    ]
)
_CUSTOMERS = StructType(
    [
        StructField("customer_id", StringType(), True),
        StructField("customer_unique_id", StringType(), True),
        StructField("customer_state", StringType(), True),
        StructField("customer_zip_code_prefix", StringType(), True),
    ]
)
_PROMISES = StructType(
    [
        StructField("order_id", StringType(), True),
        StructField("estimated_delivery_ts", StringType(), True),
    ]
)


def _json(path_key: str, schema: StructType):
    path = spark.conf.get(path_key)  # noqa: F821
    return spark.read.schema(schema).json(path)  # noqa: F821


@dp.view(name="order_items")
def order_items():
    return _json("retailpulse.order_items_path", _ORDER_ITEMS)


@dp.view(name="order_reviews")
def order_reviews():
    return _json("retailpulse.order_reviews_path", _REVIEWS)


@dp.view(name="customers")
def customers():
    return _json("retailpulse.customers_path", _CUSTOMERS)


@dp.view(name="delivery_promises")
def delivery_promises():
    return _json("retailpulse.delivery_promises_path", _PROMISES)
