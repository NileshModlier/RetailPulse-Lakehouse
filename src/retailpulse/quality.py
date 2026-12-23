"""Silver quality rules for order events.

The Python predicates and the Spark SQL expressions are built from the same
constants. ``order_events_clean`` expects every rule to pass.
``order_events_quarantine`` keeps the rows that fail, with the rule names.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import datetime, timedelta

from retailpulse.events import STATUS_RANK

RULE_NAMES = ("valid_order_id", "known_status", "sensible_time")

ORDER_ID_REGEX = r"^[0-9a-fA-F]{32}$"
TIMESTAMP_REGEX = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}$"
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S"
# Spark SQL string literal for TIMESTAMP_FORMAT. The backslashes escape quotes.
TIMESTAMP_FORMAT_SQL = "yyyy-MM-dd\\'T\\'HH:mm:ss"
PURCHASE_TS_MIN = "2016-01-01T00:00:00"
PURCHASE_TS_MAX = "2030-01-01T00:00:00"
MAX_EVENT_LAG_DAYS = 180

_ORDER_ID_PATTERN = re.compile(ORDER_ID_REGEX)
_TIMESTAMP_PATTERN = re.compile(TIMESTAMP_REGEX)
_PURCHASE_MIN = datetime.strptime(PURCHASE_TS_MIN, TIMESTAMP_FORMAT)
_PURCHASE_MAX = datetime.strptime(PURCHASE_TS_MAX, TIMESTAMP_FORMAT)


def valid_order_id(row: Mapping[str, object]) -> bool:
    """True when order_id is a 32-character hex id, the Olist order key."""

    order_id = row.get("order_id")
    return isinstance(order_id, str) and _ORDER_ID_PATTERN.fullmatch(order_id) is not None


def known_status(row: Mapping[str, object]) -> bool:
    """True when status is one of the replay-engine status names."""

    return row.get("status") in STATUS_RANK


def sensible_time(row: Mapping[str, object]) -> bool:
    """True when both timestamps parse and the event falls in a plausible window.

    The event cannot precede the purchase. It cannot be more than
    ``MAX_EVENT_LAG_DAYS`` after the purchase. The purchase itself must fall
    in ``[PURCHASE_TS_MIN, PURCHASE_TS_MAX)``.
    """

    purchase = _parse_timestamp(row.get("purchase_ts"))
    event = _parse_timestamp(row.get("event_time"))
    if purchase is None or event is None:
        return False
    if purchase < _PURCHASE_MIN or purchase >= _PURCHASE_MAX:
        return False
    if event < purchase:
        return False
    return event <= purchase + timedelta(days=MAX_EVENT_LAG_DAYS)


PREDICATES = {
    "valid_order_id": valid_order_id,
    "known_status": known_status,
    "sensible_time": sensible_time,
}


def _timestamp_sql(column: str) -> str:
    return f"to_timestamp({column}, '{TIMESTAMP_FORMAT_SQL}')"


def _expectation_sql() -> dict[str, str]:
    statuses = ", ".join(f"'{status}'" for status in STATUS_RANK)
    purchase = _timestamp_sql("purchase_ts")
    event = _timestamp_sql("event_time")
    timestamp_shape = TIMESTAMP_REGEX
    return {
        "valid_order_id": (
            f"order_id IS NOT NULL AND order_id RLIKE '{ORDER_ID_REGEX}'"
        ),
        "known_status": f"status IS NOT NULL AND status IN ({statuses})",
        "sensible_time": (
            "purchase_ts IS NOT NULL AND event_time IS NOT NULL "
            f"AND purchase_ts RLIKE '{timestamp_shape}' "
            f"AND event_time RLIKE '{timestamp_shape}' "
            f"AND {purchase} IS NOT NULL AND {event} IS NOT NULL "
            f"AND {event} >= {purchase} "
            f"AND {event} <= {purchase} + INTERVAL {MAX_EVENT_LAG_DAYS} DAYS "
            f"AND {purchase} >= TIMESTAMP '{PURCHASE_TS_MIN.replace('T', ' ')}' "
            f"AND {purchase} < TIMESTAMP '{PURCHASE_TS_MAX.replace('T', ' ')}'"
        ),
    }


EXPECTATIONS = _expectation_sql()


def failed_rules(row: Mapping[str, object]) -> tuple[str, ...]:
    """Rule names that reject this row, in contract order."""

    return tuple(name for name in RULE_NAMES if not PREDICATES[name](row))


def clean_where_sql() -> str:
    """SQL predicate for rows that pass every expectation."""

    return " AND ".join(f"({EXPECTATIONS[name]})" for name in RULE_NAMES)


def quarantine_where_sql() -> str:
    """SQL predicate for rows that fail at least one expectation."""

    return f"NOT ({clean_where_sql()})"


def failed_rules_sql() -> str:
    """Spark SQL expression: array of failed rule names, nulls removed."""

    cases = ", ".join(
        f"CASE WHEN NOT ({EXPECTATIONS[name]}) THEN '{name}' END" for name in RULE_NAMES
    )
    return f"filter(array({cases}), rule -> rule IS NOT NULL)"


def _parse_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or _TIMESTAMP_PATTERN.fullmatch(value) is None:
        return None
    try:
        return datetime.strptime(value, TIMESTAMP_FORMAT)
    except ValueError:
        return None
