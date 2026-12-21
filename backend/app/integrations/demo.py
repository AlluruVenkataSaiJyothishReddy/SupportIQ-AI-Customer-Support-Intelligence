from typing import Any

from app.core.config import OperationsMode
from app.integrations.base import OperationResult
from app.models.approval import ActionType, OperationStatus


class DemoAdapter:
    """Contacts no external system and never reports a real success."""

    mode = OperationsMode.DEMO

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
