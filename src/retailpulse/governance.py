"""Access policy for RetailPulse customer geography.

``retail_admin`` sees every state and the full ZIP prefix. ``analyst`` sees
every state with the prefix masked. ``regional_manager`` sees assigned
states only, with a clear prefix inside those states. Any other principal
is denied.
"""

from dataclasses import dataclass

ROLES = ("retail_admin", "analyst", "regional_manager")
REDACTED_ZIP = "*****"

# Unity Catalog tag value on the column. The key is ``pii``.
PII_TAGS = {
    "gold.customer_geo.customer_zip_code_prefix": "zip_prefix",
    "gold.customer_geo.customer_unique_id": "identifier",
    "gold.customer_geo.customer_id": "identifier",
    "gold.customer_rfm.customer_unique_id": "identifier",
}

NATIONAL_GOLD = (
    "daily_sales",
    "seller_delivery",
    "review_trend",
    "product_price_history",
)
CUSTOMER_COLUMNS = (
    "customer_id",
    "customer_unique_id",
    "customer_state",
    "customer_zip_code_prefix",
)

_VIEW_ROLES = {
    "customers_admin": frozenset({"retail_admin"}),
    "customers_analyst": frozenset({"retail_admin", "analyst"}),
    "customers_regional": frozenset({"regional_manager"}),
}


@dataclass(frozen=True)
class Principal:
    """One resolved role plus the states a regional manager may see."""

    role: str | None
    allowed_states: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        states = frozenset(
            normalized
            for state in self.allowed_states
            if (normalized := _norm_state(state)) is not None
        )
        object.__setattr__(self, "allowed_states", states)


def row_visible(
    role: str | None,
    state: str | None,
    allowed_states: frozenset[str],
) -> bool:
    """Return whether this role may read a customer row in ``state``."""

    if role in ("retail_admin", "analyst"):
        return True
    if role == "regional_manager":
        normalized = _norm_state(state)
        return normalized is not None and normalized in allowed_states
    return False


def mask_zip_prefix(
    zip_prefix: str | None,
    *,
    role: str | None,
    state: str | None,
    allowed_states: frozenset[str],
) -> str | None:
    """Mask a ZIP prefix. Null stays null. Unknown roles are redacted."""

    if zip_prefix is None:
        return None
    if role == "retail_admin":
        return zip_prefix
    normalized = _norm_state(state)
    if role == "regional_manager" and normalized is not None and normalized in allowed_states:
        return zip_prefix
    if role in ("analyst", "regional_manager"):
        return _partial_zip(zip_prefix)
    return REDACTED_ZIP


def visible_customer(row: dict[str, object], principal: Principal) -> dict[str, object] | None:
    """Project one customer row through the row filter and the ZIP mask."""

    state = _text(row.get("customer_state"))
    if not row_visible(principal.role, state, principal.allowed_states):
        return None
    shown = {column: row.get(column) for column in CUSTOMER_COLUMNS}
    shown["customer_zip_code_prefix"] = mask_zip_prefix(
        _text(row.get("customer_zip_code_prefix")),
        role=principal.role,
        state=state,
        allowed_states=principal.allowed_states,
    )
    return shown


def restricted_view(
    view: str,
    row: dict[str, object],
    principal: Principal,
) -> dict[str, object] | None:
    """Apply one governance view. A role outside that view sees no row."""

    if view not in _VIEW_ROLES:
        raise ValueError(view)
    if principal.role not in _VIEW_ROLES[view]:
        return None
    return visible_customer(row, principal)


def can_select(role: str | None, object_name: str) -> bool:
    """Whether ``role`` is granted SELECT. Unknown roles and objects are denied."""

    if role not in ROLES:
        return False
    if object_name in NATIONAL_GOLD or object_name == "customer_geo":
        return True
    if object_name == "customer_rfm":
        return role in ("retail_admin", "analyst")
    if object_name == "principal_scope":
        return role == "retail_admin"
    if object_name in _VIEW_ROLES:
        return role in _VIEW_ROLES[object_name]
    return False


def _partial_zip(zip_prefix: str) -> str:
    if len(zip_prefix) <= 2:
        return "*" * len(zip_prefix)
    hidden = len(zip_prefix) - 2
    return zip_prefix[:2] + ("*" * hidden)


def _norm_state(state: str | None) -> str | None:
    if state is None:
        return None
    text = str(state).strip().upper()
    return text or None


def _text(value: object) -> str | None:
    if value is None:
        return None
    return str(value)
