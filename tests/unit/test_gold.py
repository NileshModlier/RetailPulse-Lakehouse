"""Gold KPI math and the published table, Genie, and dashboard contracts."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import yaml

from retailpulse.gold import (
    average_review_score,
    build_customer_rfm,
    build_daily_sales,
    build_product_price_history,
    build_review_trend,
    build_seller_delivery,
    late_share,
    on_time_rate,
    repeat_customer_rate,
    revenue,
)
from retailpulse.gold_sql import (
    CUSTOMER_RFM_SQL,
    DAILY_SALES_SQL,
    PRODUCT_PRICE_HISTORY_SQL,
    REVIEW_TREND_SQL,
    SELLER_DELIVERY_SQL,
)

ROOT = Path(__file__).resolve().parents[2]


def _line(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "order_id": "order-1",
        "order_item_id": 1,
        "product_id": "product-1",
        "seller_id": "seller-1",
        "customer_unique_id": "customer-1",
        "price": "10.00",
        "freight_value": "2.50",
        "purchase_ts": "2018-01-10T08:00:00",
        "status": "delivered",
        "delivered_ts": "2018-01-20T08:00:00",
        "estimated_delivery_ts": "2018-01-22T00:00:00",
    }
    row.update(overrides)
    return row


def test_revenue_excludes_freight_and_canceled_orders():
    lines = [
        _line(price="10.00", freight_value="5.00"),
        _line(order_id="order-2", price="7.50", freight_value="1.00"),
        _line(order_id="order-3", price="100.00", status="canceled"),
        _line(order_id="order-4", price="40.00", status="unavailable"),
    ]

    assert revenue([lines[0], lines[1]]) == Decimal("17.50")
    sales = build_daily_sales(lines)
    assert sales == [
        {
            "sale_date": date(2018, 1, 10),
            "orders": 2,
            "units": 2,
            "revenue": Decimal("17.50"),
            "freight": Decimal("6.00"),
            "gross_revenue": Decimal("23.50"),
            "average_order_value": Decimal("8.75"),
        }
    ]


def test_daily_sales_counts_a_multi_item_order_once():
    sales = build_daily_sales(
        [
            _line(order_item_id=1, price="10.00"),
            _line(order_item_id=2, price="4.00", product_id="product-2"),
        ]
    )

    assert sales[0]["orders"] == 1
    assert sales[0]["units"] == 2
    assert sales[0]["revenue"] == Decimal("14.00")


def test_on_time_rate_and_late_share():
    assert on_time_rate(4, 3) == Decimal("0.7500")
    assert late_share(4, 1) == Decimal("0.2500")
    assert on_time_rate(0, 0) is None

    rows = build_seller_delivery(
        [
            _line(order_id="on-time", estimated_delivery_ts="2018-01-22T00:00:00"),
            _line(
                order_id="on-time",
                order_item_id=2,
                price="3.00",
                estimated_delivery_ts="2018-01-22T00:00:00",
            ),
            _line(
                order_id="late",
                seller_id="seller-1",
                delivered_ts="2018-01-25T00:00:00",
                estimated_delivery_ts="2018-01-22T00:00:00",
            ),
            _line(
                order_id="other-seller",
                seller_id="seller-2",
                delivered_ts="2018-01-21T00:00:00",
                estimated_delivery_ts="2018-01-21T00:00:00",
            ),
            _line(order_id="ignored", status="shipped"),
        ]
    )

    assert rows == [
        {
            "seller_id": "seller-1",
            "delivered_orders": 2,
            "on_time_orders": 1,
            "late_orders": 1,
            "on_time_rate": Decimal("0.5000"),
            "late_share": Decimal("0.5000"),
        },
        {
            "seller_id": "seller-2",
            "delivered_orders": 1,
            "on_time_orders": 1,
            "late_orders": 0,
            "on_time_rate": Decimal("1.0000"),
            "late_share": Decimal("0.0000"),
        },
    ]


def test_repeat_customer_rate_and_rfm_segments():
    lines = [
        _line(
            order_id="a1",
            customer_unique_id="ann",
            price="10.00",
            purchase_ts="2018-01-01T00:00:00",
        ),
        _line(
            order_id="a2",
            customer_unique_id="ann",
            price="10.00",
            purchase_ts="2018-06-01T00:00:00",
        ),
        _line(
            order_id="b1",
            customer_unique_id="bea",
            price="100.00",
            purchase_ts="2018-06-01T00:00:00",
        ),
        _line(
            order_id="c1",
            customer_unique_id="cy",
            price="5.00",
            purchase_ts="2018-01-01T00:00:00",
        ),
        _line(order_id="x", customer_unique_id="cy", price="80.00", status="canceled"),
    ]
    rows = build_customer_rfm(lines)
    by_id = {row["customer_unique_id"]: row for row in rows}

    assert by_id["ann"]["frequency"] == 2
    assert by_id["ann"]["is_repeat"] is True
    assert by_id["ann"]["monetary"] == Decimal("20.00")
    assert by_id["ann"]["recency_days"] == 0
    assert by_id["bea"]["frequency"] == 1
    assert by_id["bea"]["monetary"] == Decimal("100.00")
    assert by_id["cy"]["recency_days"] == 151
    assert by_id["cy"]["monetary"] == Decimal("5.00")
    rate = repeat_customer_rate(len(rows), sum(row["is_repeat"] for row in rows))
    assert rate == Decimal("0.3333")
    assert {row["rfm_segment"] for row in rows} <= {
        "Champions",
        "Loyal",
        "At risk",
        "Big spenders",
        "Recent",
        "Hibernating",
        "Core",
    }
    assert all(1 <= row["r_score"] <= 5 for row in rows)


def test_review_scores_ignore_values_outside_the_scale():
    assert average_review_score([5, 3]) == Decimal("4.00")
    assert average_review_score([]) is None

    trend = build_review_trend(
        [
            {"review_creation_date": "2018-02-01T10:00:00", "review_score": 5},
            {"review_creation_date": "2018-02-01", "review_score": 1},
            {"review_creation_date": "2018-02-01", "review_score": 0},
            {"review_creation_date": "2018-02-02", "review_score": 4},
        ]
    )

    assert trend[0]["reviews"] == 2
    assert trend[0]["average_score"] == Decimal("3.00")
    assert trend[0]["score_5"] == 1
    assert trend[0]["score_1"] == 1
    assert trend[0]["low_score_share"] == Decimal("0.5000")
    assert trend[1]["average_score"] == Decimal("4.00")


def test_product_price_history_averages_the_day():
    history = build_product_price_history(
        [
            _line(product_id="sku", price="10.00"),
            _line(product_id="sku", order_item_id=2, price="20.00"),
            _line(product_id="sku", order_id="gone", price="99.00", status="canceled"),
        ]
    )

    assert history == [
        {
            "product_id": "sku",
            "sale_date": date(2018, 1, 10),
            "units": 2,
            "revenue": Decimal("30.00"),
            "min_price": Decimal("10.00"),
            "max_price": Decimal("20.00"),
            "average_price": Decimal("15.00"),
        }
    ]


def test_gold_sql_uses_the_kpi_rules():
    for statement in (DAILY_SALES_SQL, CUSTOMER_RFM_SQL, PRODUCT_PRICE_HISTORY_SQL):
        assert "NOT IN ('canceled', 'unavailable')" in statement
        assert "SUM(i.price)" in statement or "SUM(price)" in statement
    assert "delivered_date <= estimated_date" in SELLER_DELIVERY_SQL
    assert "o.status = 'delivered'" in SELLER_DELIVERY_SQL
    assert "review_score BETWEEN 1 AND 5" in REVIEW_TREND_SQL
    assert "NTILE(5)" in CUSTOMER_RFM_SQL
    for name in (
        "gold.daily_sales",
        "gold.seller_delivery",
        "gold.customer_rfm",
        "gold.review_trend",
        "gold.product_price_history",
    ):
        matches = list((ROOT / "pipelines" / "retailpulse" / "gold").glob("*.py"))
        assert any(f'name="{name}"' in path.read_text(encoding="utf-8") for path in matches)


def test_genie_space_covers_descriptions_synonyms_trusted_sql_and_benchmarks():
    document = yaml.safe_load(
        (ROOT / "resources" / "retailpulse.genie.yml").read_text(encoding="utf-8")
    )
    space = document["resources"]["genie_spaces"]["retailpulse"]["serialized_space"]
    tables = space["data_sources"]["tables"]
    identifiers = [table["identifier"] for table in tables]
    assert identifiers == sorted(identifiers)
    assert [identifier.split(".")[-1] for identifier in identifiers] == [
        "customer_rfm",
        "daily_sales",
        "product_price_history",
        "review_trend",
        "seller_delivery",
    ]
    assert all(table["description"] for table in tables)
    synonyms = [
        synonym
        for table in tables
        for column in table.get("column_configs", [])
        for synonym in column.get("synonyms", [])
    ]
    assert "sales" in synonyms
    assert "on time delivery" in synonyms
    assert "review score" in synonyms
    measures = space["instructions"]["sql_snippets"]["measures"]
    assert [measure["alias"] for measure in measures] == [
        "revenue",
        "on_time_rate",
        "late_share",
        "repeat_customer_rate",
        "average_review_score",
    ]
    trusted = space["instructions"]["example_question_sqls"]
    assert len(trusted) == 5
    benchmarks = space["benchmarks"]["questions"]
    assert len(benchmarks) == 5
    assert all(
        answer["format"] == "SQL" and answer["content"]
        for question in benchmarks
        for answer in question["answer"]
    )
    ids = _genie_ids(space)
    assert len(ids) == len(set(ids))
    assert all(len(value) == 32 and value.islower() for value in ids)


def test_dashboards_query_the_gold_tables():
    expected = {
        "revenue_analysis.lvdash.json": "daily_sales",
        "delivery_analysis.lvdash.json": "seller_delivery",
        "review_trends.lvdash.json": "review_trend",
        "rfm_segmentation.lvdash.json": "customer_rfm",
    }
    listing = yaml.safe_load(
        (ROOT / "resources" / "gold.dashboards.yml").read_text(encoding="utf-8")
    )
    names = set(listing["resources"]["dashboards"])
    assert names == {
        "revenue_analysis",
        "delivery_analysis",
        "review_trends",
        "rfm_segmentation",
    }
    for filename, table in expected.items():
        dashboard = json.loads((ROOT / "dashboards" / filename).read_text(encoding="utf-8"))
        query = "".join(dashboard["datasets"][0]["queryLines"])
        assert table in query
        assert dashboard["pages"][0]["layoutVersion"] == "GRID_V1"


def _genie_ids(space: dict) -> list[str]:
    found = [question["id"] for question in space["config"]["sample_questions"]]
    instructions = space["instructions"]
    found.extend(item["id"] for item in instructions["text_instructions"])
    found.extend(item["id"] for item in instructions["example_question_sqls"])
    snippets = instructions["sql_snippets"]
    for key in ("filters", "expressions", "measures"):
        found.extend(item["id"] for item in snippets[key])
    found.extend(question["id"] for question in space["benchmarks"]["questions"])
    return found
