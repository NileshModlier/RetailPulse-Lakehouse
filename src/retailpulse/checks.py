"""Operational checks for the RetailPulse refresh.

Three checks run after the pipeline update: order reconciliation, revenue
validation, and known-quirk tracking. A count of a known quirk is a report.
An unknown status, or a delivered order that also has invoiced or processing,
fails the run.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from retailpulse.events import STATUS_RANK
from retailpulse.gold import EXCLUDED_SALE_STATUSES, MONEY, build_daily_sales

RECONCILIATION = "reconciliation"
REVENUE_VALIDATION = "revenue_validation"
KNOWN_QUIRKS = "known_quirks"
BRITISH_CANCELED = "cancelled"
INVENTED_STATUSES = frozenset({"invoiced", "processing"})


@dataclass(frozen=True)
class Quirk:
    """One Olist behavior RetailPulse records instead of treating as a new defect."""

    quirk_id: str
    summary: str


KNOWN_QUIRK_CATALOG = (
    Quirk("cancelled_spelling", "British spelling cancelled is quarantined."),
    Quirk("missing_approval", "An order with no approval time has no approved event."),
    Quirk("estimated_delivery_ignored", "The delivery estimate is not a status event."),
    Quirk("no_invented_statuses", "A delivered order does not gain invoiced or processing."),
    Quirk("freight_excluded", "Revenue is item price. Freight is stored beside it."),
    Quirk("canceled_excluded", "Canceled and unavailable orders stay out of revenue."),
)

_QUIRK_IDS = tuple(quirk.quirk_id for quirk in KNOWN_QUIRK_CATALOG)
_FAIL_WHEN_PRESENT = frozenset({"no_invented_statuses"})


@dataclass(frozen=True)
class CheckResult:
    """One check outcome. ``observed`` and ``expected`` are short report text."""

    name: str
    passed: bool
    observed: str
    expected: str


@dataclass(frozen=True)
class CheckSnapshot:
    """Rows the check task collected from silver, gold, and the order-item files."""

    events: tuple[Mapping[str, object], ...]
    current_orders: tuple[Mapping[str, object], ...]
    statuses: tuple[str, ...]
    sales: tuple[Mapping[str, object], ...]
    source_lines: tuple[Mapping[str, object], ...]


def run_checks(snapshot: CheckSnapshot) -> list[CheckResult]:
    """Reconciliation, revenue validation, then known-quirk tracking."""

    return [
        reconcile_orders(snapshot.events, snapshot.current_orders),
        validate_revenue(snapshot.sales, snapshot.source_lines),
        track_quirks(snapshot),
    ]


def reconcile_orders(
    events: Sequence[Mapping[str, object]],
    current_orders: Sequence[Mapping[str, object]],
) -> CheckResult:
    """Clean events and the current order table name the same orders."""

    current_ids = [str(row["order_id"]) for row in current_orders]
    if len(current_ids) != len(set(current_ids)):
        return CheckResult(
            RECONCILIATION,
            False,
            "duplicate order_id in orders_current",
            "one current row per order",
        )
    clean = {str(event["order_id"]) for event in events}
    current = set(current_ids)
    if clean == current:
        count = str(len(clean))
        return CheckResult(RECONCILIATION, True, f"orders={count}", f"orders={count}")
    only_clean = sorted(clean - current)[:5]
    only_current = sorted(current - clean)[:5]
    return CheckResult(
        RECONCILIATION,
        False,
        f"only_clean={only_clean} only_current={only_current}",
        "same order ids",
    )


def validate_revenue(
    sales: Sequence[Mapping[str, object]],
    source_lines: Sequence[Mapping[str, object]],
) -> CheckResult:
    """Gold daily revenue matches item price, and each day keeps the money identity."""

    expected = build_daily_sales(_source_lines(source_lines))
    expected_by_day = {_day_key(row["sale_date"]): _money(row["revenue"]) for row in expected}
    observed_by_day: dict[str, Decimal] = {}
    problems: list[str] = []
    for row in sales:
        day = _day_key(row["sale_date"])
        if day in observed_by_day:
            problems.append(f"duplicate sale_date {day}")
        observed_by_day[day] = _money(row["revenue"])
        problems.extend(_money_problems(row))
    if observed_by_day != expected_by_day:
        problems.append("daily revenue does not match item price")
    expected_total = _sum(expected_by_day.values())
    observed_total = _sum(observed_by_day.values())
    if not problems:
        text = f"days={len(observed_by_day)} revenue={observed_total}"
        return CheckResult(REVENUE_VALIDATION, True, text, text)
    return CheckResult(
        REVENUE_VALIDATION,
        False,
        f"revenue={observed_total}; " + "; ".join(dict.fromkeys(problems)),
        f"revenue={expected_total} and revenue + freight = gross",
    )


def track_quirks(snapshot: CheckSnapshot) -> CheckResult:
    """Report known quirk counts. Unknown statuses and invented statuses fail."""

    unknown = sorted(
        {
            status
            for status in (str(value) for value in snapshot.statuses)
            if status not in STATUS_RANK and status != BRITISH_CANCELED
        }
    )
    counts = _quirk_counts(snapshot)
    failures = [quirk_id for quirk_id in _FAIL_WHEN_PRESENT if counts[quirk_id] != 0]
    observed = ", ".join(f"{quirk_id}={counts[quirk_id]}" for quirk_id in _QUIRK_IDS)
    if unknown or failures:
        detail = observed
        if unknown:
            detail = f"unknown_status={unknown[0]}; {detail}"
        return CheckResult(
            KNOWN_QUIRKS,
            False,
            detail,
            "known quirk ids only, and no_invented_statuses=0",
        )
    return CheckResult(KNOWN_QUIRKS, True, observed, "known quirk ids only")


def format_results(results: Sequence[CheckResult]) -> str:
    """Plain-text report for the job log."""

    lines = []
    for result in results:
        state = "PASS" if result.passed else "FAIL"
        lines.append(
            f"{state} {result.name}: observed {result.observed}; expected {result.expected}"
        )
    return "\n".join(lines)


def _quirk_counts(snapshot: CheckSnapshot) -> dict[str, int]:
    grouped: dict[str, set[str]] = defaultdict(set)
    for event in snapshot.events:
        grouped[str(event["order_id"])].add(str(event["status"]))
    missing_approval = sum(1 for statuses in grouped.values() if "approved" not in statuses)
    invented = sum(
        1
        for statuses in grouped.values()
        if "delivered" in statuses and statuses & INVENTED_STATUSES
    )
    freight_lines = 0
    for line in _source_lines(snapshot.source_lines):
        if str(line["status"]) in EXCLUDED_SALE_STATUSES:
            continue
        if _money(line["freight_value"]) > 0:
            freight_lines += 1
    canceled = sum(
        1 for row in snapshot.current_orders if str(row["status"]) in EXCLUDED_SALE_STATUSES
    )
    cancelled = sum(1 for status in snapshot.statuses if str(status) == BRITISH_CANCELED)
    return {
        "cancelled_spelling": cancelled,
        "missing_approval": missing_approval,
        "estimated_delivery_ignored": 0,
        "no_invented_statuses": invented,
        "freight_excluded": freight_lines,
        "canceled_excluded": canceled,
    }


def _source_lines(lines: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    prepared: list[dict[str, object]] = []
    for line in lines:
        if line.get("price") is None:
            continue
        freight = line.get("freight_value")
        prepared.append({**line, "freight_value": 0 if freight is None else freight})
    return prepared


def _money_problems(row: Mapping[str, object]) -> list[str]:
    revenue = _money(row["revenue"])
    freight = _money(row["freight"])
    gross = _money(row["gross_revenue"])
    orders = int(row["orders"])
    problems: list[str] = []
    if revenue + freight != gross:
        problems.append("gross revenue is not price plus freight")
    if revenue < 0 or freight < 0:
        problems.append("negative amount")
    if orders <= 0:
        problems.append("orders must be positive")
        return problems
    average = _money(row["average_order_value"])
    if average != _money(revenue / Decimal(orders)):
        problems.append("average order value")
    return problems


def _money(value: object) -> Decimal:
    amount = value if isinstance(value, Decimal) else Decimal(str(value))
    return amount.quantize(MONEY, rounding=ROUND_HALF_UP)


def _sum(values: object) -> Decimal:
    total = sum((value for value in values), Decimal("0"))
    return _money(total)


def _day_key(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]
