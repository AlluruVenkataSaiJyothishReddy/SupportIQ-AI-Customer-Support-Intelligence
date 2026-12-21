from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from app.core.config import OperationsMode
from app.integrations.base import OperationResult, Order
from app.models.approval import ActionType, OperationStatus

DEMO_CUSTOMER_EMAIL = "demo.customer@example.com"


def _order(reference: str, status: str, total: str, can_cancel: bool) -> Order:
    amount = Decimal(total)
    return Order(reference, DEMO_CUSTOMER_EMAIL, status, amount, amount, "USD", can_cancel)


# Invented orders, matching the tickets created by `app.cli seed-demo`.
DEMO_ORDERS = [
    _order("ORD-90001", "delivered", "89.99", can_cancel=False),
    _order("ORD-90002", "processing", "240.00", can_cancel=True),
    _order("ORD-90003", "delivered", "34.50", can_cancel=False),
]


class DemoAdapter:
    """Contacts no external system and never reports a real success."""

    mode = OperationsMode.DEMO

    def __init__(self, orders: Iterable[Order] = DEMO_ORDERS):
        self._orders = {order.reference: order for order in orders}

    def get_order(self, reference: str) -> Order | None:
        return self._orders.get(reference)

    def execute(
        self, action: ActionType, arguments: dict[str, Any], idempotency_key: str
    ) -> OperationResult:
        what = {
            ActionType.REFUND: "No money was refunded",
            ActionType.CANCEL_ORDER: "No order was cancelled",
        }[action]
        return OperationResult(
            status=OperationStatus.SIMULATED,
            detail=f"SIMULATION ONLY. {what}.",
            provider_reference=f"DEMO-{idempotency_key}",
        )

    def find_operation(self, idempotency_key: str) -> OperationResult | None:
        return None
