"""Gold KPI calculations for RetailPulse.

These functions are the business specification. The Lakeflow materialized
views in ``pipelines/retailpulse/gold`` implement the same rules in SQL.
Canceled and unavailable orders are excluded from sales, RFM, and price
history. Delivery KPIs include only orders whose current status is delivered.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

EXCLUDED_SALE_STATUSES = frozenset({"canceled", "unavailable"})
DELIVERED_STATUS = "delivered"
RFM_BUCKETS = 5

MONEY = Decimal("0.01")
RATE = Decimal("0.0001")


def revenue(lines: Sequence[Mapping[str, object]]) -> Decimal:
    """Merchandise revenue: sum of item price, freight excluded."""

    total = sum((_money(line["price"]) for line in lines), Decimal("0"))
    return _quantize(total, MONEY)


def on_time_rate(delivered_orders: int, on_time_orders: int) -> Decimal | None:
    """Share of delivered orders that arrived on or before the estimate."""

    return _rate(on_time_orders, delivered_orders)


def late_share(delivered_orders: int, late_orders: int) -> Decimal | None:
    """Share of delivered orders that arrived after the estimate."""

    return _rate(late_orders, delivered_orders)


def repeat_customer_rate(customers: int, repeat_customers: int) -> Decimal | None:
    """Share of customers with at least two purchase orders."""

    return _rate(repeat_customers, customers)


def average_review_score(scores: Sequence[int]) -> Decimal | None:
    """Mean review score. Empty input has no score."""

    if not scores:
        return None
    total = sum((Decimal(score) for score in scores), Decimal("0"))
    return _quantize(total / Decimal(len(scores)), MONEY)


def build_daily_sales(lines: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """One row per purchase date for orders that are still saleable."""

    grouped: dict[date, list[Mapping[str, object]]] = defaultdict(list)
    for line in lines:
        if _sale_status(line) in EXCLUDED_SALE_STATUSES:
            continue
        grouped[_day(line["purchase_ts"])].append(line)

    rows: list[dict[str, object]] = []
    for sale_date in sorted(grouped):
        day_lines = grouped[sale_date]
        orders = len({line["order_id"] for line in day_lines})
        day_revenue = revenue(day_lines)
        freight = _quantize(
            sum((_money(line["freight_value"]) for line in day_lines), Decimal("0")),
            MONEY,
        )
        rows.append(
            {
                "sale_date": sale_date,
                "orders": orders,
                "units": len(day_lines),
                "revenue": day_revenue,
                "freight": freight,
                "gross_revenue": _quantize(day_revenue + freight, MONEY),
                "average_order_value": _quantize(day_revenue / Decimal(orders), MONEY),
            }
        )
    return rows


def build_seller_delivery(lines: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """One row per seller. Each delivered order counts once per seller."""

    seen: dict[str, dict[str, tuple[date, date]]] = defaultdict(dict)
    for line in lines:
        if _sale_status(line) != DELIVERED_STATUS:
            continue
        seller_id = str(line["seller_id"])
        order_id = str(line["order_id"])
        seen[seller_id][order_id] = (
            _day(line["delivered_ts"]),
            _day(line["estimated_delivery_ts"]),
        )

    rows: list[dict[str, object]] = []
    for seller_id in sorted(seen):
        outcomes = list(seen[seller_id].values())
        delivered = len(outcomes)
        on_time = sum(1 for delivered_on, estimated_on in outcomes if delivered_on <= estimated_on)
        late = delivered - on_time
        rows.append(
            {
                "seller_id": seller_id,
                "delivered_orders": delivered,
                "on_time_orders": on_time,
                "late_orders": late,
                "on_time_rate": on_time_rate(delivered, on_time),
                "late_share": late_share(delivered, late),
            }
        )
    return rows


def build_customer_rfm(
    lines: Sequence[Mapping[str, object]],
    *,
    as_of: date | None = None,
) -> list[dict[str, object]]:
    """One row per customer_unique_id.

    Recency is measured against the latest purchase date in ``lines`` unless
    ``as_of`` is passed. Scores are SQL ``NTILE(5)`` buckets, inverted so 5
    is best. Ties break on ``customer_unique_id``.
    """

    orders: dict[str, dict[str, dict[str, object]]] = defaultdict(dict)
    for line in lines:
        if _sale_status(line) in EXCLUDED_SALE_STATUSES:
            continue
        customer_id = str(line["customer_unique_id"])
        order_id = str(line["order_id"])
        bucket = orders[customer_id].setdefault(
            order_id,
            {"purchase_date": _day(line["purchase_ts"]), "monetary": Decimal("0")},
        )
        bucket["monetary"] = bucket["monetary"] + _money(line["price"])

    if not orders:
        return []

    purchase_dates = [
        order["purchase_date"]
        for customer_orders in orders.values()
        for order in customer_orders.values()
    ]
    anchor = as_of if as_of is not None else max(purchase_dates)

    prepared: list[dict[str, object]] = []
    for customer_id in orders:
        customer_orders = list(orders[customer_id].values())
        dates = [order["purchase_date"] for order in customer_orders]
        monetary = _quantize(
            sum((order["monetary"] for order in customer_orders), Decimal("0")),
            MONEY,
        )
        last_purchase = max(dates)
        prepared.append(
            {
                "customer_unique_id": customer_id,
                "recency_days": (anchor - last_purchase).days,
                "frequency": len(customer_orders),
                "monetary": monetary,
                "last_purchase_date": last_purchase,
                "first_purchase_date": min(dates),
                "is_repeat": len(customer_orders) >= 2,
            }
        )

    r_score = _quintile_scores(
        [(row["customer_unique_id"], row["recency_days"]) for row in prepared],
        higher_is_better=False,
    )
    f_score = _quintile_scores(
        [(row["customer_unique_id"], row["frequency"]) for row in prepared],
        higher_is_better=True,
    )
    m_score = _quintile_scores(
        [(row["customer_unique_id"], row["monetary"]) for row in prepared],
        higher_is_better=True,
    )
    for row in prepared:
        customer_id = str(row["customer_unique_id"])
        row["r_score"] = r_score[customer_id]
        row["f_score"] = f_score[customer_id]
        row["m_score"] = m_score[customer_id]
        row["rfm_segment"] = rfm_segment(
            r_score[customer_id], f_score[customer_id], m_score[customer_id]
        )
    prepared.sort(key=lambda row: str(row["customer_unique_id"]))
    return prepared


def rfm_segment(r_score: int, f_score: int, m_score: int) -> str:
    """Map RFM scores to one executive segment. Earlier rules win."""

    if r_score >= 4 and f_score >= 4 and m_score >= 4:
        return "Champions"
    if f_score >= 4 and r_score >= 3:
        return "Loyal"
    if r_score <= 2 and f_score >= 3:
        return "At risk"
    if m_score >= 4 and f_score <= 2:
        return "Big spenders"
    if r_score >= 4 and f_score <= 2:
        return "Recent"
    if r_score <= 2 and f_score <= 2:
        return "Hibernating"
    return "Core"


def build_review_trend(reviews: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """One row per review date. Scores outside 1 through 5 are ignored."""

    grouped: dict[date, list[int]] = defaultdict(list)
    for review in reviews:
        score = review.get("review_score")
        if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
            continue
        grouped[_day(review["review_creation_date"])].append(score)

    rows: list[dict[str, object]] = []
    for review_date in sorted(grouped):
        scores = grouped[review_date]
        low_scores = sum(1 for score in scores if score <= 2)
        row: dict[str, object] = {
            "review_date": review_date,
            "reviews": len(scores),
            "average_score": average_review_score(scores),
            "low_score_share": _rate(low_scores, len(scores)),
        }
        for score in range(1, 6):
            row[f"score_{score}"] = sum(1 for value in scores if value == score)
        rows.append(row)
    return rows


def build_product_price_history(lines: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """Observed selling price by product and purchase date.

    This is the average item price charged that day, not the category history
    in ``silver.products_history``.
    """

    grouped: dict[tuple[str, date], list[Decimal]] = defaultdict(list)
    for line in lines:
        if _sale_status(line) in EXCLUDED_SALE_STATUSES:
            continue
        key = (str(line["product_id"]), _day(line["purchase_ts"]))
        grouped[key].append(_money(line["price"]))

    rows: list[dict[str, object]] = []
    for product_id, sale_date in sorted(grouped):
        prices = grouped[(product_id, sale_date)]
        day_revenue = _quantize(sum(prices, Decimal("0")), MONEY)
        rows.append(
            {
                "product_id": product_id,
                "sale_date": sale_date,
                "units": len(prices),
                "revenue": day_revenue,
                "min_price": min(prices),
                "max_price": max(prices),
                "average_price": _quantize(day_revenue / Decimal(len(prices)), MONEY),
            }
        )
    return rows


def _quintile_scores(
    pairs: Sequence[tuple[object, object]],
    *,
    higher_is_better: bool,
) -> dict[str, int]:
    ordered = sorted(pairs, key=lambda pair: pair[0])
    ordered.sort(key=lambda pair: pair[1], reverse=higher_is_better)
    buckets = _ntile(len(ordered), RFM_BUCKETS)
    return {
        str(key): RFM_BUCKETS + 1 - bucket
        for (key, _), bucket in zip(ordered, buckets, strict=True)
    }


def _ntile(count: int, buckets: int) -> list[int]:
    """1-based SQL NTILE buckets for ``count`` already-ordered rows."""

    if count == 0:
        return []
    sizes = [count // buckets] * buckets
    for index in range(count % buckets):
        sizes[index] += 1
    assigned: list[int] = []
    for bucket, size in enumerate(sizes, start=1):
        assigned.extend([bucket] * size)
    return assigned


def _sale_status(line: Mapping[str, object]) -> str:
    return str(line["status"])


def _money(value: object) -> Decimal:
    return Decimal(str(value))


def _quantize(value: Decimal, unit: Decimal) -> Decimal:
    return value.quantize(unit, rounding=ROUND_HALF_UP)


def _rate(numerator: int, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    return _quantize(Decimal(numerator) / Decimal(denominator), RATE)


def _day(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value)
    return datetime.strptime(text[:10], "%Y-%m-%d").date()
