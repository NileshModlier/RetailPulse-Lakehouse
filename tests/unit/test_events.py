"""Event expansion cases for olist_orders_dataset rows."""

import uuid

from retailpulse.events import EVENT_ID_NAMESPACE, SOURCE, event_id_for, events_for_order


def test_delivered_order():
    events = events_for_order(
        {
            "order_id": "order-delivered",
            "customer_id": "customer-1",
            "order_status": "delivered",
            "order_purchase_timestamp": "2017-10-02 10:56:33",
            "order_approved_at": "2017-10-02 11:07:15",
            "order_delivered_carrier_date": "2017-10-04 19:55:00",
            "order_delivered_customer_date": "2017-10-10 21:25:13",
            "order_estimated_delivery_date": "2017-10-18 00:00:00",
        }
    )

    assert [(event.status, event.status_rank, event.event_time) for event in events] == [
        ("created", 1, "2017-10-02T10:56:33"),
        ("approved", 2, "2017-10-02T11:07:15"),
        ("shipped", 5, "2017-10-04T19:55:00"),
        ("delivered", 6, "2017-10-10T21:25:13"),
    ]
    assert {event.purchase_ts for event in events} == {"2017-10-02T10:56:33"}
    assert {event.source for event in events} == {SOURCE}
    assert all(event.customer_id == "customer-1" for event in events)


def test_cancelled_order():
    events = events_for_order(
        {
            "order_id": "order-canceled",
            "customer_id": "customer-2",
            "order_status": "cancelled",
            "order_purchase_timestamp": "2018-01-01 08:00:00",
            "order_approved_at": "2018-01-01 08:30:00",
            "order_delivered_carrier_date": "",
            "order_delivered_customer_date": "",
            "order_estimated_delivery_date": "2018-01-15 00:00:00",
        }
    )

    assert [event.status for event in events] == ["created", "approved", "canceled"]
    canceled = events[-1]
    assert canceled.status_rank == 7
    assert canceled.event_time == "2018-01-01T08:30:00"
    assert "delivered" not in {event.status for event in events}
    assert "shipped" not in {event.status for event in events}


def test_invoiced_order():
    events = events_for_order(
        {
            "order_id": "order-invoiced",
            "customer_id": "customer-3",
            "order_status": "invoiced",
            "order_purchase_timestamp": "2018-02-01 09:00:00",
            "order_approved_at": "2018-02-01 09:15:00",
            "order_delivered_carrier_date": "",
            "order_delivered_customer_date": "",
        }
    )

    assert [event.status for event in events] == ["created", "approved", "invoiced"]
    invoiced = events[-1]
    assert invoiced.status_rank == 3
    assert invoiced.event_time == "2018-02-01T09:15:00"
    assert invoiced.purchase_ts == "2018-02-01T09:00:00"


def test_missing_approval_time():
    events = events_for_order(
        {
            "order_id": "order-no-approval",
            "customer_id": "customer-4",
            "order_status": "delivered",
            "order_purchase_timestamp": "2018-03-01 12:00:00",
            "order_approved_at": "",
            "order_delivered_carrier_date": "2018-03-03 09:00:00",
            "order_delivered_customer_date": "2018-03-08 16:45:00",
        }
    )

    assert [event.status for event in events] == ["created", "shipped", "delivered"]
    assert all(event.status != "approved" for event in events)


def test_deterministic_ids():
    row = {
        "order_id": "order-stable",
        "customer_id": "customer-5",
        "order_status": "approved",
        "order_purchase_timestamp": "2018-04-01 10:00:00",
        "order_approved_at": "2018-04-01 10:05:00",
    }

    first = events_for_order(row)
    second = events_for_order(row)

    assert [event.event_id for event in first] == [event.event_id for event in second]
    assert [event.event_id for event in first] == [
        event_id_for("order-stable", "created"),
        event_id_for("order-stable", "approved"),
    ]
    assert first[0].event_id == str(uuid.uuid5(EVENT_ID_NAMESPACE, "order-stable:created"))
    assert first[1].event_id == str(uuid.uuid5(EVENT_ID_NAMESPACE, "order-stable:approved"))
