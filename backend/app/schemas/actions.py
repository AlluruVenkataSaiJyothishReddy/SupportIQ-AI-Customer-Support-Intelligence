"""The complete list of sensitive actions, with strictly validated arguments."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

from app.models.approval import ActionType
from app.schemas.text import StorableText

OrderReference = Annotated[str, StringConstraints(pattern=r"^ORD-[0-9]{1,12}(-[0-9]{1,12})?$")]
Reason = Annotated[
    StorableText, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)
]


class _Action(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    order_reference: OrderReference
    reason: Reason


class RefundAction(_Action):
    action: Literal[ActionType.REFUND]
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: Literal["USD"] = "USD"


class CancelOrderAction(_Action):
    action: Literal[ActionType.CANCEL_ORDER]


SensitiveAction = Annotated[RefundAction | CancelOrderAction, Field(discriminator="action")]
sensitive_action_adapter: TypeAdapter[RefundAction | CancelOrderAction] = TypeAdapter(
    SensitiveAction
)
