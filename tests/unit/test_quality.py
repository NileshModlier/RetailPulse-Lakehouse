"""Expectation coverage and rule validation for the silver order events."""

from pathlib import Path

from retailpulse.events import STATUS_RANK
from retailpulse.quality import (
    EXPECTATIONS,
    MAX_EVENT_LAG_DAYS,
    PURCHASE_TS_MAX,
    PURCHASE_TS_MIN,
    RULE_NAMES,
    failed_rules,
)

ROOT = Path(__file__).resolve().parents[2]


def _event(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "event_id": "evt-1",
        "order_id": "a" * 32,
        "customer_id": "b" * 32,
        "status": "delivered",
        "status_rank": 6,
        "purchase_ts": "2018-01-01T00:00:00",
        "event_time": "2018-01-05T12:00:00",
        "source": "olist_orders_dataset",
    }
    row.update(overrides)
    return row


def test_expectation_coverage():
    assert RULE_NAMES == ("valid_order_id", "known_status", "sensible_time")
    assert tuple(EXPECTATIONS) == RULE_NAMES

    order_sql = EXPECTATIONS["valid_order_id"]
    status_sql = EXPECTATIONS["known_status"]
    time_sql = EXPECTATIONS["sensible_time"]
    assert "RLIKE" in order_sql
    assert "32" in order_sql
    for status in STATUS_RANK:
        assert f"'{status}'" in status_sql
    assert "cancelled" not in status_sql
    assert str(MAX_EVENT_LAG_DAYS) in time_sql
    assert PURCHASE_TS_MIN.replace("T", " ") in time_sql
    assert PURCHASE_TS_MAX.replace("T", " ") in time_sql

    silver = ROOT / "pipelines" / "retailpulse" / "silver"
    order_events = (silver / "order_events.py").read_text(encoding="utf-8")
    orders_current = (silver / "orders_current.py").read_text(encoding="utf-8")
    products_history = (silver / "products_history.py").read_text(encoding="utf-8")

    assert "expect_all_or_drop(EXPECTATIONS)" in order_events
    assert 'name="silver.order_events_clean"' in order_events
    assert 'name="silver.order_events_quarantine"' in order_events
    assert "failed_rules" in order_events
    assert 'name="silver.orders_current"' in orders_current
    assert 'stored_as_scd_type="1"' in orders_current
    assert 'name="silver.products_history"' in products_history
    assert 'stored_as_scd_type="2"' in products_history
    assert "cloudFiles" not in order_events
    assert "cloudFiles" not in products_history


def test_rule_validation_accepts_a_clean_event():
    assert failed_rules(_event()) == ()


def test_rule_validation_rejects_each_rule_on_its_own():
    assert failed_rules(_event(order_id="order-delivered")) == ("valid_order_id",)
    assert failed_rules(_event(order_id="")) == ("valid_order_id",)
    assert failed_rules(_event(order_id=None)) == ("valid_order_id",)
    assert failed_rules(_event(order_id="A" * 31)) == ("valid_order_id",)
    assert failed_rules(_event(order_id="G" * 32)) == ("valid_order_id",)

    assert failed_rules(_event(status="returned")) == ("known_status",)
    assert failed_rules(_event(status="cancelled")) == ("known_status",)
    assert failed_rules(_event(status=None)) == ("known_status",)

    assert failed_rules(_event(event_time="2017-12-31T23:59:59")) == ("sensible_time",)
    assert failed_rules(_event(event_time="not-a-timestamp")) == ("sensible_time",)
    assert failed_rules(_event(event_time=None)) == ("sensible_time",)
    assert failed_rules(_event(purchase_ts="2015-12-31T23:59:59")) == ("sensible_time",)
    assert failed_rules(_event(purchase_ts="2030-01-01T00:00:00")) == ("sensible_time",)


def test_rule_validation_time_window_boundary():
    assert failed_rules(_event(event_time="2018-06-30T00:00:00")) == ()
    assert failed_rules(_event(event_time="2018-06-30T00:00:01")) == ("sensible_time",)
    opened = _event(purchase_ts="2016-01-01T00:00:00", event_time="2016-01-01T00:00:00")
    assert failed_rules(opened) == ()


def test_rule_validation_reports_every_failed_rule():
    assert failed_rules(
        _event(order_id="bad", status="nope", event_time="1999-01-01T00:00:00")
    ) == RULE_NAMES
