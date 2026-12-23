"""SCD Type 1 and Type 2 apply with out-of-order sequence handling.

Lakeflow AUTO CDC is the runtime for ``silver.orders_current`` and
``silver.products_history``. These functions specify the same keys and
sequence, so tests can check the outcome without a warehouse.

Events are applied in arrival order. ``sequence`` decides which event wins,
not the order of the list.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

ORDERS_CURRENT_KEY = ("order_id",)
ORDERS_CURRENT_SEQUENCE = ("event_time", "status_rank")
ORDERS_CURRENT_VALUES = (
    "customer_id",
    "status",
    "status_rank",
    "purchase_ts",
    "event_time",
    "event_id",
    "source",
)

PRODUCTS_HISTORY_KEY = ("product_id",)
PRODUCTS_HISTORY_SEQUENCE = ("event_time", "change_rank")
PRODUCTS_HISTORY_TRACKED = ("category_name", "weight_g")
PRODUCTS_HISTORY_VALUES = (
    "category_name",
    "weight_g",
    "event_time",
    "change_rank",
)


@dataclass
class _Version:
    sequence: tuple[object, ...]
    tracked: tuple[object, ...]
    values: dict[str, object]
    end: tuple[object, ...] | None = None


def apply_scd_type1(
    events: Sequence[Mapping[str, object]],
    *,
    key: Sequence[str] = ORDERS_CURRENT_KEY,
    sequence: Sequence[str] = ORDERS_CURRENT_SEQUENCE,
    values: Sequence[str] = ORDERS_CURRENT_VALUES,
) -> list[dict[str, object]]:
    """Keep one current row per key.

    A later arrival replaces the row only when its sequence is greater than
    or equal to the sequence already stored. An older sequence is ignored.
    """

    current: dict[tuple[object, ...], tuple[tuple[object, ...], dict[str, object]]] = {}
    for event in events:
        identity = _take(event, key)
        incoming = _take(event, sequence)
        stored = current.get(identity)
        if stored is not None and incoming < stored[0]:
            continue
        row = {field: event[field] for field in (*key, *values)}
        current[identity] = (incoming, row)
    ordered = sorted(current.items(), key=lambda item: item[0])
    return [stored[1] for _, stored in ordered]


def apply_scd_type2(
    events: Sequence[Mapping[str, object]],
    *,
    key: Sequence[str] = PRODUCTS_HISTORY_KEY,
    sequence: Sequence[str] = PRODUCTS_HISTORY_SEQUENCE,
    tracked: Sequence[str] = PRODUCTS_HISTORY_TRACKED,
    values: Sequence[str] = PRODUCTS_HISTORY_VALUES,
) -> list[dict[str, object]]:
    """Keep a version history per key.

    ``__START_AT`` is the sequence of the version. ``__END_AT`` is the
    sequence of the next version, or ``None`` for the current version.
    A new version is opened only when a tracked column changes. An event
    that arrives late is placed by its sequence, and the open version stays
    the one with the greatest sequence.
    """

    groups: dict[tuple[object, ...], list[_Version]] = {}
    for event in events:
        identity = _take(event, key)
        versions = groups.setdefault(identity, [])
        _upsert_version(
            versions,
            sequence=_take(event, sequence),
            tracked=_take(event, tracked),
            values={field: event[field] for field in (*key, *values)},
        )
        _close_versions(_collapse(versions))

    rows: list[dict[str, object]] = []
    for identity in sorted(groups):
        for version in groups[identity]:
            row = dict(version.values)
            row["__START_AT"] = version.sequence
            row["__END_AT"] = version.end
            rows.append(row)
    return rows


def _upsert_version(
    versions: list[_Version],
    *,
    sequence: tuple[object, ...],
    tracked: tuple[object, ...],
    values: dict[str, object],
) -> None:
    for version in versions:
        if version.sequence == sequence:
            version.tracked = tracked
            version.values = values
            return
    versions.append(_Version(sequence=sequence, tracked=tracked, values=values))


def _collapse(versions: list[_Version]) -> list[_Version]:
    """Drop a version when its tracked values repeat the previous version."""

    ordered = sorted(versions, key=lambda version: version.sequence)
    collapsed: list[_Version] = []
    for version in ordered:
        if collapsed and collapsed[-1].tracked == version.tracked:
            continue
        collapsed.append(version)
    versions[:] = collapsed
    return versions


def _close_versions(versions: list[_Version]) -> None:
    for index, version in enumerate(versions):
        if index + 1 < len(versions):
            version.end = versions[index + 1].sequence
        else:
            version.end = None


def _take(event: Mapping[str, object], fields: Sequence[str]) -> tuple[object, ...]:
    missing = [field for field in fields if field not in event]
    if missing:
        joined = ", ".join(missing)
        raise ValueError(f"CDC event is missing {joined}")
    return tuple(event[field] for field in fields)
