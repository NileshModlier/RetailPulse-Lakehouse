"""Restricted views, the access matrix, and ZIP prefix masks."""

from pathlib import Path

from retailpulse.governance import (
    NATIONAL_GOLD,
    PII_TAGS,
    REDACTED_ZIP,
    ROLES,
    Principal,
    can_select,
    mask_zip_prefix,
    restricted_view,
    row_visible,
    visible_customer,
)
from retailpulse.governance_sql import (
    ACCESS_SQL,
    CUSTOMER_GEO_ROW_FILTER,
    CUSTOMER_GEO_SCHEMA,
    FUNCTIONS_SQL,
)

ROOT = Path(__file__).resolve().parents[2]

_ROWS = (
    {
        "customer_id": "c-sp",
        "customer_unique_id": "ann",
        "customer_state": "SP",
        "customer_zip_code_prefix": "01310",
    },
    {
        "customer_id": "c-rj",
        "customer_unique_id": "bea",
        "customer_state": "rj",
        "customer_zip_code_prefix": "22041",
    },
)


def _see(principal: Principal) -> dict[str, dict]:
    shown = [visible_customer(row, principal) for row in _ROWS]
    return {row["customer_state"]: row for row in shown if row is not None}


def test_admin_sees_every_state_and_a_clear_zip():
    seen = _see(Principal("retail_admin"))
    assert set(seen) == {"SP", "rj"}
    assert seen["SP"]["customer_zip_code_prefix"] == "01310"
    assert seen["rj"]["customer_zip_code_prefix"] == "22041"


def test_analyst_sees_every_state_with_a_masked_zip():
    seen = _see(Principal("analyst"))
    assert set(seen) == {"SP", "rj"}
    assert seen["SP"]["customer_zip_code_prefix"] == "01***"
    assert seen["rj"]["customer_zip_code_prefix"] == "22***"


def test_regional_manager_sees_only_the_assigned_state():
    seen = _see(Principal("regional_manager", frozenset({"sp"})))
    assert set(seen) == {"SP"}
    assert seen["SP"]["customer_zip_code_prefix"] == "01310"
    assert not row_visible("regional_manager", "RJ", frozenset({"SP"}))
    masked = mask_zip_prefix(
        "22041",
        role="regional_manager",
        state="RJ",
        allowed_states=frozenset({"SP"}),
    )
    assert masked == "22***"


def test_regional_manager_without_a_state_is_denied():
    assert _see(Principal("regional_manager")) == {}


def test_unknown_principal_is_denied_and_the_zip_is_redacted():
    assert _see(Principal(None)) == {}
    assert _see(Principal("intern")) == {}
    assert (
        mask_zip_prefix("01310", role=None, state="SP", allowed_states=frozenset())
        == REDACTED_ZIP
    )
    assert mask_zip_prefix(None, role="analyst", state="SP", allowed_states=frozenset()) is None


def test_null_state_stays_with_analysts_and_leaves_the_region():
    row = {**_ROWS[0], "customer_state": None}
    assert visible_customer(row, Principal("analyst"))["customer_id"] == "c-sp"
    regional = Principal("regional_manager", frozenset({"SP"}))
    assert visible_customer(row, regional) is None


def test_short_zip_prefix_is_fully_masked_for_an_analyst():
    assert mask_zip_prefix("01", role="analyst", state="SP", allowed_states=frozenset()) == "**"


def test_restricted_views_follow_the_role():
    admin = Principal("retail_admin")
    analyst = Principal("analyst")
    regional = Principal("regional_manager", frozenset({"SP"}))
    row = _ROWS[0]

    assert restricted_view("customers_admin", row, admin)["customer_id"] == "c-sp"
    assert restricted_view("customers_admin", row, analyst) is None
    analyst_row = restricted_view("customers_analyst", row, analyst)
    assert analyst_row["customer_zip_code_prefix"] == "01***"
    assert restricted_view("customers_analyst", row, admin)["customer_zip_code_prefix"] == "01310"
    assert restricted_view("customers_regional", row, regional)["customer_state"] == "SP"
    assert restricted_view("customers_regional", _ROWS[1], regional) is None
    assert restricted_view("customers_regional", row, analyst) is None


def test_access_matrix_denies_by_default():
    for role in ROLES:
        for table in NATIONAL_GOLD:
            assert can_select(role, table)
        assert can_select(role, "customer_geo")
    assert can_select("retail_admin", "customer_rfm")
    assert can_select("analyst", "customer_rfm")
    assert not can_select("regional_manager", "customer_rfm")
    assert can_select("retail_admin", "principal_scope")
    assert not can_select("analyst", "principal_scope")
    assert not can_select("regional_manager", "principal_scope")
    assert can_select("retail_admin", "customers_admin")
    assert not can_select("analyst", "customers_admin")
    assert can_select("analyst", "customers_analyst")
    assert can_select("regional_manager", "customers_regional")
    assert not can_select("analyst", "customers_regional")
    assert not can_select(None, "daily_sales")
    assert not can_select("retail_admin", "orders_current")


def test_sql_defines_filters_masks_tags_and_closed_grants():
    functions = (ROOT / "resources" / "governance.functions.sql").read_text(encoding="utf-8")
    access = (ROOT / "resources" / "governance.access.sql").read_text(encoding="utf-8")
    assert functions == FUNCTIONS_SQL
    assert access == ACCESS_SQL
    assert "is_account_group_member('retail_admin')" in functions
    assert "is_account_group_member('analyst')" in functions
    assert "is_account_group_member('regional_manager')" in functions
    assert "governance.principal_scope" in functions
    assert "current_user(), 'retail_admin'" in functions
    assert REDACTED_ZIP in functions
    assert "OR true" not in functions.lower()
    assert CUSTOMER_GEO_ROW_FILTER.startswith("ROW FILTER governance.allow_customer_state")
    assert "MASK governance.mask_zip_prefix" in CUSTOMER_GEO_SCHEMA
    pipeline = (ROOT / "pipelines" / "retailpulse" / "gold" / "customer_geo.py").read_text(
        encoding="utf-8"
    )
    assert "row_filter=CUSTOMER_GEO_ROW_FILTER" in pipeline
    assert 'name="gold.customer_geo"' in pipeline
    for column, tag in PII_TAGS.items():
        table, leaf = column.rsplit(".", 1)
        assert f"ALTER TABLE {table} ALTER COLUMN {leaf} SET TAGS ('pii' = '{tag}');" in access
    assert "account users" not in access
    assert "GRANT SELECT ON TABLE gold.customer_rfm TO `regional_manager`" not in access
    for role in ROLES:
        assert f"TO `{role}`" in access
    source = (ROOT / "pipelines" / "retailpulse" / "gold" / "sources.py").read_text(
        encoding="utf-8"
    )
    assert '"customer_state"' in source
    assert '"customer_zip_code_prefix"' in source
