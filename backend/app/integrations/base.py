"""Contract between SupportIQ and the systems that move money or change orders."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from app.core.config import OperationsMode
from app.models.approval import ActionType, OperationStatus


class OperationRejected(Exception):
    """The provider definitely did not perform the operation.

    Raise this ONLY when that is certain. Any other exception is recorded as UNKNOWN, because
    after a timeout the operation may in fact have gone through.
    """


class ProviderUnavailable(Exception):
    """A read-only question could not be answered. Nothing was changed."""


@dataclass(frozen=True)
class Order:
    reference: str
    customer_email: str
    status: str
    total: Decimal
    refundable: Decimal
    currency: str
    can_cancel: bool


@dataclass(frozen=True)
class OperationResult:
    status: OperationStatus
    detail: str
    provider_reference: str | None = None


class OperationsAdapter(Protocol):
    mode: OperationsMode

    def get_order(self, reference: str) -> Order | None:
        """The order, or None if it does not exist. Raises ProviderUnavailable."""
        ...

    def execute(
        self, action: ActionType, arguments: dict[str, Any], idempotency_key: str
    ) -> OperationResult:
        """Perform the action at most once per idempotency key."""
        ...

    def find_operation(self, idempotency_key: str) -> OperationResult | None:
        """What happened to an earlier execute(), or None if the provider never received it.
        Raises ProviderUnavailable."""
        ...
