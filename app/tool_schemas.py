"""Strict model arguments and the fixed set of model-visible functions."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrderStatusArgs(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    order_id: int = Field(gt=0)


class ShippingStatusArgs(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    order_id: int = Field(gt=0)


class SupportTicketArgs(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    order_id: int = Field(gt=0)
    description: str = Field(min_length=1, max_length=500)

    @field_validator("description")
    @classmethod
    def description_must_contain_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("description cannot be empty")
        return value


_ORDER_ID_PARAMETERS = {
    "type": "object",
    "properties": {
        "order_id": {"type": "integer", "description": "The TechNova order number."}
    },
    "required": ["order_id"],
    "additionalProperties": False,
}

OLLAMA_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_order_status",
            "description": "Look up the product and current order status for the signed-in simulated customer.",
            "parameters": _ORDER_ID_PARAMETERS,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_shipping_status",
            "description": "Look up the shipping status and tracking number for the signed-in simulated customer.",
            "parameters": _ORDER_ID_PARAMETERS,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_support_ticket",
            "description": "Create a support ticket only after the customer confirms the proposed details.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "integer", "description": "The TechNova order number."},
                    "description": {
                        "type": "string",
                        "description": "A concise description of the support issue (1 to 500 characters).",
                        "minLength": 1,
                        "maxLength": 500,
                    },
                },
                "required": ["order_id", "description"],
                "additionalProperties": False,
            },
        },
    },
]
