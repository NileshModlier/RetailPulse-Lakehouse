"""Order status events expanded from one Olist orders row.

A row in ``olist_orders_dataset`` is a snapshot. This module turns that
snapshot into the status events the row actually records. It does not read
files and it does not talk to Lakeflow.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

SOURCE = "olist_orders_dataset"

# Fixed namespace for UUID5 event ids. Do not change it: ids are part of the contract.
EVENT_ID_NAMESPACE = uuid.UUID("6f9c2a4e-1b7d-4e8a-9c3f-5d2b8a7e4c10")

# Olist spells the terminal status "canceled". "cancelled" is accepted on input.
STATUS_RANK: dict[str, int] = {
    "created": 1,
    "approved": 2,
    "invoiced": 3,
    "processing": 4,
    "shipped": 5,
    "delivered": 6,
    "canceled": 7,
    "unavailable": 8,
}

# Timestamp column that records a status. Statuses absent from this map are
# recorded only by the current order_status value.
_STATUS_TIMESTAMP_FIELD: dict[str, str] = {
    "created": "order_purchase_timestamp",
    "approved": "order_approved_at",
    "shipped": "order_delivered_carrier_date",
    "delivered": "order_delivered_customer_date",
}

_TIMESTAMP_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S.%f",
)

_MISSING = {"", "null", "none", "nan"}

CONTRACT_FIELDS = (
    "event_id",
    "order_id",
    "customer_id",
    "status",
    "status_rank",
    "purchase_ts",
    "event_time",
    "source",
)


@dataclass(frozen=True)
class OrderEvent:
    """One status transition for one order."""

    event_id: str
    order_id: str
    customer_id: str
    status: str
    status_rank: int
    purchase_ts: str
    event_time: str
    source: str

    def to_dict(self) -> dict[str, object]:
        return {
            "event_id": self.event_id,
            "order_id": self.order_id,
            "customer_id": self.customer_id,
            "status": self.status,
            "status_rank": self.status_rank,
            "purchase_ts": self.purchase_ts,
            "event_time": self.event_time,
            "source": self.source,
        }


def event_id_for(order_id: str, status: str) -> str:
    """Stable id for an order status. The same pair always returns the same id."""

    return str(uuid.uuid5(EVENT_ID_NAMESPACE, f"{order_id}:{status}"))


def events_for_order(row: Mapping[str, object]) -> list[OrderEvent]:
    """Expand one orders row into status events, ordered by status rank.

    A timestamp-backed status is emitted when its column is present. The
    current ``order_status`` is always emitted. Estimated delivery is ignored.
    """

    order_id = _required_text(row, "order_id")
    customer_id = _required_text(row, "customer_id")
    status = _normalize_status(_required_text(row, "order_status"), order_id)
    purchase_at = _required_timestamp(row, "order_purchase_timestamp", order_id)
    purchase_ts = _format_timestamp(purchase_at)

    evidenced: dict[str, datetime] = {"created": purchase_at}
    for status_name, field in _STATUS_TIMESTAMP_FIELD.items():
        if status_name == "created":
            continue
        parsed = _optional_timestamp(row, field, order_id)
        if parsed is not None:
            evidenced[status_name] = parsed

    if status not in evidenced:
        evidenced[status] = _event_time_from_prior(status, evidenced, order_id)

    events: list[OrderEvent] = []
    for status_name, event_at in sorted(evidenced.items(), key=lambda item: STATUS_RANK[item[0]]):
        events.append(
            OrderEvent(
                event_id=event_id_for(order_id, status_name),
                order_id=order_id,
                customer_id=customer_id,
                status=status_name,
                status_rank=STATUS_RANK[status_name],
                purchase_ts=purchase_ts,
                event_time=_format_timestamp(event_at),
                source=SOURCE,
            )
        )
    return events


def _event_time_from_prior(
    status: str,
    evidenced: dict[str, datetime],
    order_id: str,
) -> datetime:
    rank = STATUS_RANK[status]
    prior = [moment for name, moment in evidenced.items() if STATUS_RANK[name] < rank]
    if not prior:
        raise ValueError(f"Order {order_id} has no earlier timestamp for status {status}")
    return max(prior)


def _normalize_status(value: str, order_id: str) -> str:
    status = value.strip().lower()
    if status == "cancelled":
        status = "canceled"
    if status not in STATUS_RANK:
        known = ", ".join(STATUS_RANK)
        raise ValueError(f"Order {order_id} has unknown order_status {value!r}. Known: {known}")
    return status


def _required_text(row: Mapping[str, object], field: str) -> str:
    value = row.get(field)
    if _is_missing(value):
        raise ValueError(f"Order row is missing {field}")
    return str(value).strip()


def _required_timestamp(row: Mapping[str, object], field: str, order_id: str) -> datetime:
    parsed = _optional_timestamp(row, field, order_id)
    if parsed is None:
        raise ValueError(f"Order {order_id} is missing {field}")
    return parsed


def _optional_timestamp(
    row: Mapping[str, object],
    field: str,
    order_id: str,
) -> datetime | None:
    value = row.get(field)
    if _is_missing(value):
        return None
    return _parse_timestamp(str(value).strip(), field, order_id)


def _parse_timestamp(text: str, field: str, order_id: str) -> datetime:
    for fmt in _TIMESTAMP_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return parsed.replace(microsecond=0)
    raise ValueError(f"Order {order_id} has unparseable {field}: {text}")


def _format_timestamp(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%S")


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip().lower() in _MISSING
