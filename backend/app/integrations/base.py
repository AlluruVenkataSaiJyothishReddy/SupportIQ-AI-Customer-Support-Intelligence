"""Contract between SupportIQ and the systems that move money or change orders.

Phase 4 adds the sandbox and production sides of this interface.
"""

from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import OperationsMode
from app.models.approval import ActionType, OperationStatus


class OperationRejected(Exception):
    """The provider definitely did not perform the operation.

    Raise this ONLY when that is certain. Any other exception is recorded as UNKNOWN, because
    after a timeout the operation may in fact have gone through.
    """


@dataclass(frozen=True)
class OperationResult:
    status: OperationStatus
    detail: str
    provider_reference: str | None = None


class OperationsAdapter(Protocol):
    mode: OperationsMode

    def execute(
        self, action: ActionType, arguments: dict[str, Any], idempotency_key: str
    ) -> OperationResult: ...
