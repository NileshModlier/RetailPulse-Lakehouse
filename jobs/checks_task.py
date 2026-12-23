"""Check task for retailpulse_refresh.

Collects silver, gold, and order items, then runs the three operational
checks. Results are appended to governance.check_results. A failed check
returns exit code 1 after that write.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import datetime, timezone

from retailpulse.checks import CheckResult, CheckSnapshot, format_results, run_checks
from retailpulse.checks_sql import (
    CLEAN_EVENTS_SQL,
    CURRENT_ORDERS_SQL,
    DAILY_SALES_SQL,
    QUARANTINE_SQL,
    sql_for,
)

_RESULT_COLUMNS = ("checked_at", "check_name", "passed", "observed", "expected")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run RetailPulse operational checks.")
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--items", required=True)
    args = parser.parse_args(argv)
    spark = _spark()
    snapshot = load_snapshot(spark, args.catalog, args.items)
    results = run_checks(snapshot)
    print(format_results(results))
    _write_results(spark, args.catalog, results)
    return 0 if all(result.passed for result in results) else 1


def load_snapshot(spark: object, catalog: str, items_path: str) -> CheckSnapshot:
    """Read published tables and the order-item files into one snapshot."""

    from pyspark.sql.types import DoubleType, IntegerType, StringType, StructField, StructType

    items_schema = StructType(
        [
            StructField("order_id", StringType(), True),
            StructField("order_item_id", IntegerType(), True),
            StructField("product_id", StringType(), True),
            StructField("seller_id", StringType(), True),
            StructField("price", DoubleType(), True),
            StructField("freight_value", DoubleType(), True),
        ]
    )
    current = spark.sql(sql_for(CURRENT_ORDERS_SQL, catalog))  # type: ignore[attr-defined]
    items = spark.read.schema(items_schema).json(items_path)  # type: ignore[attr-defined]
    lines = items.join(current, "order_id", "inner").select(
        "order_id", "price", "freight_value", "status", "purchase_ts"
    )
    events = spark.sql(sql_for(CLEAN_EVENTS_SQL, catalog))  # type: ignore[attr-defined]
    quarantine = spark.sql(sql_for(QUARANTINE_SQL, catalog))  # type: ignore[attr-defined]
    sales = spark.sql(sql_for(DAILY_SALES_SQL, catalog))  # type: ignore[attr-defined]
    event_rows = _rows(events)
    return CheckSnapshot(
        events=event_rows,
        current_orders=_rows(current),
        statuses=tuple(row["status"] for row in event_rows)
        + tuple(row["status"] for row in _rows(quarantine)),
        sales=_rows(sales),
        source_lines=_rows(lines),
    )


def _write_results(spark: object, catalog: str, results: Sequence[CheckResult]) -> None:
    checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    rows = [
        (checked_at, result.name, result.passed, result.observed, result.expected)
        for result in results
    ]
    frame = spark.createDataFrame(rows, list(_RESULT_COLUMNS))  # type: ignore[attr-defined]
    table = sql_for("{catalog}.governance.check_results", catalog)
    frame.write.mode("append").saveAsTable(table)  # type: ignore[attr-defined]


def _rows(frame: object) -> tuple[dict[str, object], ...]:
    return tuple(row.asDict() for row in frame.collect())  # type: ignore[attr-defined]


def _spark() -> object:
    from pyspark.sql import SparkSession

    return SparkSession.builder.getOrCreate()


if __name__ == "__main__":
    raise SystemExit(main())
