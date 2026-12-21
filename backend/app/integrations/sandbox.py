"""Adapter for a commerce system's TEST environment, over HTTP.

The API it expects is implemented by the bundled server in backend/sandbox and described in
docs/business-operations.md.
"""

import json
from decimal import Decimal
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import OperationsMode
from app.core.http import send_limited
from app.integrations.base import (
    OperationRejected,
    OperationResult,
    Order,
    ProviderUnavailable,
)
from app.models.approval import ActionType, OperationStatus

_PATHS = {ActionType.REFUND: "v1/refunds", ActionType.CANCEL_ORDER: "v1/cancellations"}


class _Environment(BaseModel):
    environment: str


class _OrderReply(BaseModel):
    environment: Literal["sandbox"]
    reference: str
    customer_email: str
    status: str
    total: Decimal
    refundable: Decimal
    currency: str
    can_cancel: bool


class _OperationReply(BaseModel):
    environment: Literal["sandbox"]
    id: str
    idempotency_key: str
    action: ActionType
    order_reference: str
    amount: Decimal | None = None
    status: Literal["succeeded", "processing", "declined"]
    reason: str | None = None


class SandboxAdapter:
    mode = OperationsMode.SANDBOX

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_seconds: float,
        transport: httpx.BaseTransport | None = None,
    ):
        self._timeout = timeout_seconds
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            transport=transport,
        )

    def _send(self, method: str, path: str, **kwargs: Any) -> tuple[int, bytes]:
        return send_limited(self._client, method, path, timeout=self._timeout, **kwargs)

    def _read(self, path: str) -> bytes | None:
        """GET a document, or None if the provider says it does not exist."""
        try:
            status, body = self._send("GET", path)
        except httpx.HTTPError as exc:
            raise ProviderUnavailable("The order system did not answer") from exc
        if status == 404:
            # A wrong URL also gives 404, so insist on the provider's own "not found" answer.
            try:
                if json.loads(body) == {"environment": "sandbox", "error": "not_found"}:
                    return None
            except ValueError:
                pass
        if status != 200:
            raise ProviderUnavailable(f"The order system answered with HTTP {status}")
        return body

    def get_order(self, reference: str) -> Order | None:
        body = self._read(f"v1/orders/{reference}")
        if body is None:
            return None
        try:
            reply = _OrderReply.model_validate_json(body)
        except ValidationError as exc:
            raise ProviderUnavailable("Unreadable answer from the order system") from exc
        if reply.reference != reference:
            raise ProviderUnavailable("The order system returned a different order")
        return Order(**reply.model_dump(exclude={"environment"}))

    def execute(
        self, action: ActionType, arguments: dict[str, Any], idempotency_key: str
    ) -> OperationResult:
        self._require_sandbox()
        try:
            status, body = self._send(
                "POST",
                _PATHS[action],
                json={k: v for k, v in arguments.items() if k != "action"},
                headers={"Idempotency-Key": idempotency_key},
            )
        except httpx.ConnectError as exc:
            raise OperationRejected("could not connect, so nothing was sent") from exc
        if status not in (200, 409):
            raise RuntimeError(f"Unexpected HTTP {status}")
        reply = _OperationReply.model_validate_json(body)
        amount = arguments.get("amount")
        if (
            reply.idempotency_key != idempotency_key
            or reply.action != action
            or reply.order_reference != arguments["order_reference"]
            or reply.amount != (Decimal(amount) if amount is not None else None)
        ):
            raise RuntimeError("The provider described a different operation")
        result = self._to_result(reply)
        if result.status is OperationStatus.FAILED:
            raise OperationRejected(reply.reason or "declined")
        return result

    def _require_sandbox(self) -> None:
        """Ask first: with a wrong URL, the POST itself could move real money."""
        try:
            status, body = self._send("GET", "v1/environment")
            environment = _Environment.model_validate_json(body).environment
        except (httpx.HTTPError, ValidationError) as exc:
            raise OperationRejected("could not check the environment; nothing was sent") from exc
        if status != 200 or environment != "sandbox":
            raise OperationRejected("the provider is not a sandbox; nothing was sent")

    def find_operation(self, idempotency_key: str) -> OperationResult | None:
        body = self._read(f"v1/operations/{idempotency_key}")
        if body is None:
            return None
        try:
            reply = _OperationReply.model_validate_json(body)
        except ValidationError as exc:
            raise ProviderUnavailable("Unreadable answer from the order system") from exc
        if reply.idempotency_key != idempotency_key:
            raise ProviderUnavailable("The order system returned a different operation")
        return self._to_result(reply)

    @staticmethod
    def _to_result(reply: _OperationReply) -> OperationResult:
        status, detail = {
            "succeeded": (
                OperationStatus.CONFIRMED,
                "Confirmed by the SANDBOX test system. No real money or order was involved.",
            ),
            "processing": (OperationStatus.UNKNOWN, "The provider is still processing it."),
            "declined": (OperationStatus.FAILED, f"Declined by the provider: {reply.reason}"),
        }[reply.status]
        return OperationResult(status, detail, reply.id)
