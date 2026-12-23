"""JSON batch output for the Olist replay engine."""

import csv
import json
from pathlib import Path

from retailpulse.events import SOURCE
from retailpulse.replay_events import load_orders, replay_events, replay_file, write_event_batches


def _delivered_row() -> dict[str, str]:
    return {
        "order_id": "order-delivered",
        "customer_id": "customer-1",
        "order_status": "delivered",
        "order_purchase_timestamp": "2017-10-02 10:56:33",
        "order_approved_at": "2017-10-02 11:07:15",
        "order_delivered_carrier_date": "2017-10-04 19:55:00",
        "order_delivered_customer_date": "2017-10-10 21:25:13",
        "order_estimated_delivery_date": "2017-10-18 00:00:00",
    }


def _later_row() -> dict[str, str]:
    return {
        "order_id": "order-later",
        "customer_id": "customer-9",
        "order_status": "created",
        "order_purchase_timestamp": "2018-01-01 00:00:00",
        "order_approved_at": "",
        "order_delivered_carrier_date": "",
        "order_delivered_customer_date": "",
        "order_estimated_delivery_date": "",
    }


def test_replay_order_is_independent_of_input_order():
    forward = replay_events([_delivered_row(), _later_row()])
    backward = replay_events([_later_row(), _delivered_row()])

    assert [event.event_id for event in forward] == [event.event_id for event in backward]
    assert forward[0].event_time < forward[-1].event_time


def test_writes_json_batches(tmp_path: Path):
    events = replay_events([_delivered_row(), _later_row()])
    written = write_event_batches(events, tmp_path, batch_size=3)

    assert [path.name for path in written] == ["batch_000001.json", "batch_000002.json"]
    first = json.loads(written[0].read_text(encoding="utf-8"))
    second = json.loads(written[1].read_text(encoding="utf-8"))

    assert first["batch_id"] == "000001"
    assert first["source"] == SOURCE
    assert first["event_count"] == 3
    assert len(first["events"]) == 3
    assert set(first["events"][0]) == {
        "event_id",
        "order_id",
        "customer_id",
        "status",
        "status_rank",
        "purchase_ts",
        "event_time",
        "source",
    }
    assert second["event_count"] == 2
    assert [event["event_time"] for event in first["events"] + second["events"]] == [
        event.event_time for event in events
    ]


def test_replay_file_reads_orders_csv(tmp_path: Path):
    csv_path = tmp_path / "olist_orders_dataset.csv"
    output_dir = tmp_path / "batches"
    fieldnames = list(_delivered_row())
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(_delivered_row())

    written = replay_file(csv_path, output_dir, batch_size=10)
    loaded = load_orders(csv_path)

    assert len(loaded) == 1
    assert written == [output_dir / "batch_000001.json"]
    document = json.loads(written[0].read_text(encoding="utf-8"))
    assert [event["status"] for event in document["events"]] == [
        "created",
        "approved",
        "shipped",
        "delivered",
    ]
