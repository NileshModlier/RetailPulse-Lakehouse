"""Refresh flow, operational checks, and the GitHub Actions workflow."""

import csv
from decimal import Decimal
from pathlib import Path

import yaml

from jobs.checks_task import load_snapshot
from jobs.replay_task import main as replay_main
from retailpulse.checks import (
    KNOWN_QUIRK_CATALOG,
    CheckSnapshot,
    format_results,
    run_checks,
)
from retailpulse.checks_sql import (
    CLEAN_EVENTS_SQL,
    CURRENT_ORDERS_SQL,
    DAILY_SALES_SQL,
    sql_for,
)
from retailpulse.gold import build_daily_sales

ROOT = Path(__file__).resolve().parents[2]


def _sale(price: str, freight: str, status: str = "delivered", order_id: str = "o1") -> dict:
    return {
        "order_id": order_id,
        "price": Decimal(price),
        "freight_value": Decimal(freight),
        "status": status,
        "purchase_ts": "2018-01-01T00:00:00",
    }


def _gold_from(lines: list[dict]) -> tuple[dict, ...]:
    return tuple(build_daily_sales(lines))


def _snapshot(
    lines: list[dict],
    *,
    events: tuple[dict, ...] | None = None,
    current: tuple[dict, ...] | None = None,
    statuses: tuple[str, ...] = (),
    sales: tuple[dict, ...] | None = None,
) -> CheckSnapshot:
    if events is None:
        events = tuple({"order_id": line["order_id"], "status": "delivered"} for line in lines)
    if current is None:
        current = tuple(
            {"order_id": order_id, "status": "delivered"}
            for order_id in dict.fromkeys(line["order_id"] for line in lines)
        )
    return CheckSnapshot(
        events=events,
        current_orders=current,
        statuses=statuses or tuple(event["status"] for event in events),
        sales=sales if sales is not None else _gold_from(lines),
        source_lines=tuple(lines),
    )


def test_reconciliation_requires_the_same_orders():
    lines = [_sale("10.00", "1.00")]
    assert run_checks(_snapshot(lines))[0].passed
    drifted = _snapshot(lines, current=({"order_id": "other", "status": "delivered"},))
    failed = run_checks(drifted)[0]
    assert failed.passed is False
    assert failed.name == "reconciliation"


def test_duplicate_current_order_fails_reconciliation():
    current = (
        {"order_id": "o1", "status": "delivered"},
        {"order_id": "o1", "status": "delivered"},
    )
    result = run_checks(_snapshot([_sale("10.00", "1.00")], current=current))[0]
    assert result.passed is False
    assert "duplicate" in result.observed


def test_revenue_matches_item_price_and_excludes_canceled_orders():
    lines = [
        _sale("10.00", "2.50", order_id="o1"),
        _sale("80.00", "5.00", status="canceled", order_id="o2"),
    ]
    events = (
        {"order_id": "o1", "status": "delivered"},
        {"order_id": "o2", "status": "canceled"},
    )
    current = (
        {"order_id": "o1", "status": "delivered"},
        {"order_id": "o2", "status": "canceled"},
    )
    results = run_checks(_snapshot(lines, events=events, current=current))
    revenue = results[1]
    assert revenue.passed
    assert revenue.observed == "days=1 revenue=10.00"
    quirks = results[2]
    assert quirks.passed
    assert "canceled_excluded=1" in quirks.observed
    assert "freight_excluded=1" in quirks.observed


def test_revenue_fails_when_freight_is_added_to_revenue():
    lines = [_sale("10.00", "2.50")]
    sales = _gold_from(lines)
    inflated = dict(sales[0])
    inflated["revenue"] = Decimal("12.50")
    inflated["gross_revenue"] = Decimal("15.00")
    result = run_checks(_snapshot(lines, sales=(inflated,)))[1]
    assert result.passed is False
    assert "item price" in result.observed


def test_gross_revenue_must_equal_price_plus_freight():
    lines = [_sale("10.00", "2.50")]
    sales = dict(_gold_from(lines)[0])
    sales["gross_revenue"] = Decimal("10.00")
    result = run_checks(_snapshot(lines, sales=(sales,)))[1]
    assert result.passed is False
    assert "gross revenue" in result.observed


def test_known_quirks_track_cancelled_and_missing_approval():
    lines = [_sale("10.00", "0.00")]
    events = ({"order_id": "o1", "status": "created"},)
    snapshot = _snapshot(
        lines,
        events=events,
        statuses=("created", "cancelled"),
    )
    result = run_checks(snapshot)[2]
    assert result.passed
    assert "cancelled_spelling=1" in result.observed
    assert "missing_approval=1" in result.observed
    assert "no_invented_statuses=0" in result.observed


def test_unknown_status_and_invented_statuses_fail():
    lines = [_sale("10.00", "0.00")]
    unknown = _snapshot(lines, statuses=("delivered", "shippedd"))
    assert run_checks(unknown)[2].passed is False
    invented = _snapshot(
        lines,
        events=(
            {"order_id": "o1", "status": "delivered"},
            {"order_id": "o1", "status": "invoiced"},
        ),
    )
    failed = run_checks(invented)[2]
    assert failed.passed is False
    assert "no_invented_statuses=1" in failed.observed


def test_report_names_pass_and_fail():
    text = format_results(run_checks(_snapshot([_sale("10.00", "1.00")])))
    assert "PASS reconciliation" in text
    assert "PASS revenue_validation" in text
    assert "PASS known_quirks" in text


def test_catalog_name_is_an_identifier():
    assert "main.silver.orders_current" in sql_for(CURRENT_ORDERS_SQL, "main")
    assert "gold.daily_sales" in DAILY_SALES_SQL
    assert "order_events_clean" in CLEAN_EVENTS_SQL
    try:
        sql_for(CURRENT_ORDERS_SQL, "main;drop")
    except ValueError:
        return
    raise AssertionError("catalog identifier was accepted")


def test_replay_task_replaces_previous_batches(tmp_path: Path):
    source = tmp_path / "olist_orders_dataset.csv"
    output = tmp_path / "order_events"
    output.mkdir()
    (output / "batch_000099.json").write_text("{}\n", encoding="utf-8")
    (output / "keep.txt").write_text("keep", encoding="utf-8")
    with source.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "order_id",
                "customer_id",
                "order_status",
                "order_purchase_timestamp",
                "order_approved_at",
                "order_delivered_carrier_date",
                "order_delivered_customer_date",
                "order_estimated_delivery_date",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "order_id": "order-1",
                "customer_id": "customer-1",
                "order_status": "invoiced",
                "order_purchase_timestamp": "2018-01-01 00:00:00",
                "order_approved_at": "2018-01-01 01:00:00",
                "order_delivered_carrier_date": "",
                "order_delivered_customer_date": "",
                "order_estimated_delivery_date": "2018-01-10 00:00:00",
            }
        )
    code = replay_main(
        ["--input", str(source), "--output", str(output), "--batch-size", "10"]
    )
    names = sorted(path.name for path in output.glob("batch_*.json"))
    assert code == 0
    assert names == ["batch_000001.json"]
    assert (output / "keep.txt").read_text(encoding="utf-8") == "keep"
    assert replay_main(["--input", str(tmp_path / "missing.csv"), "--output", str(output)]) == 1


def test_job_runs_replay_then_pipeline_then_checks():
    document = yaml.safe_load(
        (ROOT / "resources" / "retailpulse_refresh.job.yml").read_text(encoding="utf-8")
    )
    job = document["resources"]["jobs"]["retailpulse_refresh"]
    tasks = job["tasks"]
    keys = [task["task_key"] for task in tasks]
    assert keys == ["replay", "refresh_pipeline", "checks"]
    assert "depends_on" not in tasks[0]
    assert tasks[1]["depends_on"] == [{"task_key": "replay"}]
    assert tasks[2]["depends_on"] == [{"task_key": "refresh_pipeline"}]
    assert tasks[1]["pipeline_task"]["full_refresh"] is True
    assert "clusters" not in job
    assert job["environments"][0]["spec"]["environment_version"] == "2"
    assert tasks[0]["spark_python_task"]["python_file"].endswith("jobs/replay_task.py")
    assert tasks[2]["spark_python_task"]["python_file"].endswith("jobs/checks_task.py")
    volume = yaml.safe_load(
        (ROOT / "resources" / "silver.volume.yml").read_text(encoding="utf-8")
    )
    assert "olist_orders" in volume["resources"]["volumes"]


def test_github_actions_tests_and_deploys_the_bundle():
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "python -m pytest tests/unit -q" in workflow
    assert "databricks bundle validate --target prod" in workflow
    assert "databricks bundle deploy --target prod" in workflow
    assert "DATABRICKS_TOKEN" in workflow
    assert "Skipping deploy" in workflow


def test_delivery_doc_lists_every_known_quirk():
    text = (ROOT / "docs" / "delivery.md").read_text(encoding="utf-8")
    for quirk in KNOWN_QUIRK_CATALOG:
        assert quirk.quirk_id in text


def test_load_snapshot_is_the_check_task_reader():
    assert callable(load_snapshot)
