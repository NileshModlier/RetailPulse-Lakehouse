"""SCD Type 1 current order, applied with AUTO CDC.

``sequence_by`` is event_time, then status_rank. A late event with an older
sequence does not replace a newer current row.
"""

from pyspark import pipelines as dp
from pyspark.sql.functions import col, struct

from retailpulse.cdc import ORDERS_CURRENT_KEY, ORDERS_CURRENT_SEQUENCE

dp.create_streaming_table(
    name="silver.orders_current",
    comment=(
        "One current row per order. AUTO CDC SCD Type 1, sequenced by "
        "event_time then status_rank."
    ),
)

dp.create_auto_cdc_flow(
    target="silver.orders_current",
    source="silver.order_events_clean",
    keys=list(ORDERS_CURRENT_KEY),
    sequence_by=struct(*[col(field) for field in ORDERS_CURRENT_SEQUENCE]),
    stored_as_scd_type="1",
)
