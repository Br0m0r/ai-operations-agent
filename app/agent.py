"""A deterministic stand-in for an LLM; Phase 1 tests tool orchestration."""

import re
from pathlib import Path
from typing import Any

from app.database import DEFAULT_DATABASE_PATH
from app.tools import create_support_ticket, get_order_status, get_shipping_status

ORDER_ID_PATTERN = re.compile(r"\b(?:order\s*)?#?(\d{4,})\b", re.IGNORECASE)


def handle_message(
    message: str,
    database_path: Path = DEFAULT_DATABASE_PATH,
    *,
    confirmed: bool = False,
    pending_ticket: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Route simple messages to fixed tools and return a transcript-friendly result."""
    text = message.strip()
    ticket_intent = any(word in text.lower() for word in ("ticket", "support case", "support request"))
    match = ORDER_ID_PATTERN.search(text)
    order_id = int(match.group(1)) if match else None

    if confirmed and pending_ticket:
        ticket = create_support_ticket(
            pending_ticket["order_id"], pending_ticket["description"], database_path
        )
        if ticket is None:
            return _result("I could not find that order for this customer.")
        return _result(f"Support ticket {ticket['ticket_id']} is open for order #{ticket['order_id']}.", {
            "tool": "create_support_ticket", "result": ticket
        })

    if ticket_intent:
        if order_id is None:
            return _result("Which order is this about? Please include its order number.")
        description = re.sub(r".*?\babout\s+", "", text, flags=re.IGNORECASE).strip(" .")
        if description.lower().startswith("order #") or not description or description.lower() in {
            f"order #{order_id}".lower(), f"order {order_id}".lower()
        }:
            description = "Customer requested support for this order"
        if not confirmed:
            return {
                "response": f"I can open a support ticket for order #{order_id}: {description}. Do you confirm?",
                "tool_calls": [],
                "confirmation_required": True,
                "pending_ticket": {"order_id": order_id, "description": description},
            }
        ticket = create_support_ticket(order_id, description, database_path)
        if ticket is None:
            return _result("I could not find that order for this customer.")
        return _result(f"Support ticket {ticket['ticket_id']} is open for order #{ticket['order_id']}.", {
            "tool": "create_support_ticket", "result": ticket
        })

    if order_id is not None:
        if any(word in text.lower() for word in ("shipping", "shipment", "track", "tracking")):
            order = get_shipping_status(order_id, database_path)
            tool_name = "get_shipping_status"
            if order:
                response = f"Order #{order_id} shipping status: {order['status']}."
                if order["tracking_number"]:
                    response += f" Tracking number: {order['tracking_number']}."
            else:
                response = "I could not find that order for this customer."
        else:
            order = get_order_status(order_id, database_path)
            tool_name = "get_order_status"
            response = (
                f"Order #{order_id} for {order['product']} is {order['status']}."
                if order else "I could not find that order for this customer."
            )
        return _result(response, {"tool": tool_name, "result": order} if order else None)

    return _result("I can look up an order or help open a support ticket. What would you like to do?")


def _result(response: str, tool_call: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "response": response,
        "tool_calls": [tool_call] if tool_call else [],
        "confirmation_required": False,
        "pending_ticket": None,
    }
