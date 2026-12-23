"""CDC correctness for SCD Type 1, SCD Type 2, and out-of-order events."""

from retailpulse.cdc import apply_scd_type1, apply_scd_type2


def _order(status: str, rank: int, event_time: str, order_id: str = "a" * 32) -> dict[str, object]:
    return {
        "order_id": order_id,
        "customer_id": "b" * 32,
        "status": status,
        "status_rank": rank,
        "purchase_ts": "2018-01-01T00:00:00",
        "event_time": event_time,
        "event_id": f"{order_id}:{status}",
        "source": "olist_orders_dataset",
    }


def _product(
    category: str,
    event_time: str,
    change_rank: int = 1,
    weight_g: int = 500,
    product_id: str = "sku-1",
) -> dict[str, object]:
    return {
        "product_id": product_id,
        "category_name": category,
        "weight_g": weight_g,
        "event_time": event_time,
        "change_rank": change_rank,
    }


def test_cdc_scd_type1_keeps_the_latest_status_in_arrival_order():
    rows = apply_scd_type1(
        [
            _order("created", 1, "2018-01-01T00:00:00"),
            _order("approved", 2, "2018-01-01T00:05:00"),
            _order("delivered", 6, "2018-01-08T00:00:00"),
        ]
    )

    assert len(rows) == 1
    assert rows[0]["status"] == "delivered"
    assert rows[0]["event_time"] == "2018-01-08T00:00:00"


def test_cdc_scd_type1_ignores_an_older_out_of_order_event():
    rows = apply_scd_type1(
        [
            _order("delivered", 6, "2018-01-08T00:00:00"),
            _order("created", 1, "2018-01-01T00:00:00"),
            _order("approved", 2, "2018-01-01T00:05:00"),
        ]
    )

    assert rows[0]["status"] == "delivered"
    assert rows[0]["event_time"] == "2018-01-08T00:00:00"


def test_cdc_scd_type1_breaks_timestamp_ties_with_status_rank():
    same_time = "2018-01-02T00:00:00"
    forward = apply_scd_type1(
        [
            _order("approved", 2, same_time),
            _order("invoiced", 3, same_time),
        ]
    )
    backward = apply_scd_type1(
        [
            _order("invoiced", 3, same_time),
            _order("approved", 2, same_time),
        ]
    )

    assert forward[0]["status"] == "invoiced"
    assert backward[0]["status"] == "invoiced"


def test_cdc_scd_type1_same_sequence_is_idempotent():
    event = _order("approved", 2, "2018-01-01T00:05:00")
    once = apply_scd_type1([event])
    twice = apply_scd_type1([event, dict(event)])

    assert once == twice


def test_cdc_scd_type2_opens_and_closes_versions():
    rows = apply_scd_type2(
        [
            _product("books", "2018-01-01T00:00:00"),
            _product("audio", "2018-06-01T00:00:00"),
        ]
    )

    assert [(row["category_name"], row["__START_AT"][0], row["__END_AT"]) for row in rows] == [
        ("books", "2018-01-01T00:00:00", ("2018-06-01T00:00:00", 1)),
        ("audio", "2018-06-01T00:00:00", None),
    ]


def test_cdc_scd_type2_inserts_out_of_order_history_without_moving_current():
    rows = apply_scd_type2(
        [
            _product("audio", "2018-06-01T00:00:00"),
            _product("books", "2018-01-01T00:00:00"),
            _product("video", "2018-03-01T00:00:00"),
        ]
    )

    assert [(row["category_name"], row["__START_AT"][0], _end(row)) for row in rows] == [
        ("books", "2018-01-01T00:00:00", "2018-03-01T00:00:00"),
        ("video", "2018-03-01T00:00:00", "2018-06-01T00:00:00"),
        ("audio", "2018-06-01T00:00:00", None),
    ]
    assert rows[-1]["__END_AT"] is None


def test_cdc_scd_type2_same_attributes_do_not_open_a_new_version():
    rows = apply_scd_type2(
        [
            _product("books", "2018-06-01T00:00:00"),
            _product("books", "2018-01-01T00:00:00"),
            _product("books", "2018-06-01T00:00:00", change_rank=2),
        ]
    )

    assert len(rows) == 1
    assert rows[0]["__START_AT"] == ("2018-01-01T00:00:00", 1)
    assert rows[0]["__END_AT"] is None


def test_cdc_keeps_keys_apart():
    orders = apply_scd_type1(
        [
            _order("created", 1, "2018-01-01T00:00:00", order_id="a" * 32),
            _order("delivered", 6, "2018-02-01T00:00:00", order_id="c" * 32),
        ]
    )
    products = apply_scd_type2(
        [
            _product("books", "2018-01-01T00:00:00", product_id="sku-1"),
            _product("audio", "2018-01-01T00:00:00", product_id="sku-2"),
        ]
    )

    assert [row["status"] for row in orders] == ["created", "delivered"]
    assert [row["product_id"] for row in products] == ["sku-1", "sku-2"]


def _end(row: dict[str, object]) -> str | None:
    end = row["__END_AT"]
    if end is None:
        return None
    assert isinstance(end, tuple)
    return str(end[0])
