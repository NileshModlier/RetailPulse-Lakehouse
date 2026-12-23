"""Replay Olist orders into deterministic JSON event batches.

Reads ``olist_orders_dataset`` (CSV) and writes one JSON document per batch.
This module stays on the local filesystem: no Auto Loader and no Lakeflow.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from retailpulse.events import SOURCE, OrderEvent, events_for_order

DEFAULT_BATCH_SIZE = 1000


def load_orders(path: Path) -> list[dict[str, str]]:
    """Read an Olist orders CSV. The header row supplies the column names."""

    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path} has no header row")
        return [dict(row) for row in reader if _row_has_values(row)]


def replay_events(rows: Iterable[Mapping[str, object]]) -> list[OrderEvent]:
    """Expand every order and return one stream ordered for replay.

    Order is ``event_time``, then ``status_rank``, then ``order_id``.
    Input row order does not affect the result.
    """

    events: list[OrderEvent] = []
    for row in rows:
        events.extend(events_for_order(row))
    events.sort(key=lambda event: (event.event_time, event.status_rank, event.order_id))
    return events


def clear_event_batches(output_dir: Path) -> int:
    """Delete previous ``batch_*.json`` files so a new snapshot replaces the old one."""

    if not output_dir.exists():
        return 0
    removed = 0
    for path in output_dir.glob("batch_*.json"):
        if path.is_file():
            path.unlink()
            removed += 1
    return removed


def write_event_batches(
    events: Sequence[OrderEvent],
    output_dir: Path,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> list[Path]:
    """Write ``batch_000001.json`` and onward. Returns the files in replay order."""

    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for index, start in enumerate(range(0, len(events), batch_size), start=1):
        batch = events[start : start + batch_size]
        path = output_dir / f"batch_{index:06d}.json"
        document = {
            "batch_id": f"{index:06d}",
            "source": SOURCE,
            "event_count": len(batch),
            "events": [event.to_dict() for event in batch],
        }
        path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        written.append(path)
    return written


def replay_file(
    input_path: Path,
    output_dir: Path,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> list[Path]:
    """Load an orders CSV, replay it, and write JSON batches."""

    events = replay_events(load_orders(input_path))
    return write_event_batches(events, output_dir, batch_size)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Replay olist_orders_dataset into JSON event batches."
    )
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Path to olist_orders_dataset.csv",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Directory for batch_NNNNNN.json files",
    )
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    args = parser.parse_args(argv)
    written = replay_file(args.input, args.output, args.batch_size)
    print(f"Wrote {len(written)} batch file(s) to {args.output}")
    return 0


def _row_has_values(row: Mapping[str, str]) -> bool:
    return any(value and value.strip() for value in row.values())


if __name__ == "__main__":
    raise SystemExit(main())
