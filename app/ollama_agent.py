"""Bounded Ollama tool orchestration for the simulated support agent."""

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

import httpx
from ollama import ResponseError
from pydantic import ValidationError

from app.database import DEFAULT_DATABASE_PATH
from app.tool_schemas import (
    OLLAMA_TOOLS,
    OrderStatusArgs,
    ShippingStatusArgs,
    SupportTicketArgs,
)
from app.tools import create_support_ticket, get_order_status, get_shipping_status

MAX_TOOL_ROUNDS = 3
MAX_CONTEXT_MESSAGES = 20
SYSTEM_PROMPT = """You are TechNova's local customer support assistant.
Use the provided business tools when you need order or shipping facts. Never guess an order status, tracking number, or ticket result. Company policy lookup is not available yet; say so instead of inventing policy details. Only propose a support ticket when the customer asks to open one. The application will ask the customer to confirm ticket details before the ticket is created. Do not claim a ticket was created until the tool result confirms it."""
SAFE_TOOL_ERROR = "I couldn't safely execute that support action. Please rephrase your request."


class OllamaUnavailableError(RuntimeError):
    """The local Ollama runtime could not complete a request."""


class OllamaAgent:
    """Ask a local model for a response while keeping execution in Python."""

    def __init__(
        self,
        client: Any,
        model: str,
        database_path: Path = DEFAULT_DATABASE_PATH,
        max_tool_rounds: int = MAX_TOOL_ROUNDS,
    ) -> None:
        if max_tool_rounds < 1:
            raise ValueError("max_tool_rounds must be at least one")
        self.client = client
        self.model = model
        self.database_path = Path(database_path)
        self.max_tool_rounds = min(max_tool_rounds, MAX_TOOL_ROUNDS)

    def reply(
        self,
        messages: list[dict[str, Any]],
        pending_tool: dict[str, Any] | None = None,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        """Continue a conversation, executing only validated, allowlisted calls."""
        history = deepcopy(messages[-MAX_CONTEXT_MESSAGES:])
        tool_results: list[dict[str, Any]] = []

        if pending_tool and not confirmed:
            return self._result(
                "A support ticket is waiting for your confirmation. Send confirmed=true to create it.",
                history,
                tool_calls=tool_results,
                confirmation_required=True,
                pending_tool=pending_tool,
            )
        if confirmed and not pending_tool:
            return self._result(
                "There is no pending support action to confirm.",
                history,
                tool_calls=tool_results,
            )

        if pending_tool:
            try:
                name, arguments = self._validate_call(
                    pending_tool.get("tool"), pending_tool.get("arguments")
                )
                if name != "create_support_ticket":
                    raise ValueError("Only support tickets may be confirmed.")
            except (ValueError, ValidationError, AttributeError, TypeError):
                return self._result(SAFE_TOOL_ERROR, history, tool_calls=tool_results)

            history.append(
                {"role": "user", "content": "The customer confirmed the proposed support ticket."}
            )
            ticket = create_support_ticket(
                arguments["order_id"], arguments["description"], self.database_path
            )
            result = {
                "tool": name,
                "arguments": arguments,
                "result": ticket,
            }
            tool_results.append(result)
            history.append(self._tool_result_message(name, ticket))
            if ticket is None:
                return self._result(
                    "I couldn't find that order for this customer, so no support ticket was created.",
                    history,
                    tool_calls=tool_results,
                )

        executed_rounds = len(tool_results)
        while True:
            allow_tools = executed_rounds < self.max_tool_rounds
            response = self._chat(history, allow_tools=allow_tools)
            message = self._response_message(response)
            calls = self._value(message, "tool_calls") or []

            if not calls:
                content = self._value(message, "content") or "I couldn't produce a response. Please try again."
                history.append(self._assistant_message(message))
                return self._result(content, history, tool_calls=tool_results)

            if not allow_tools:
                return self._result(
                    "I reached the three-action limit for this request. Please ask me to continue.",
                    history,
                    tool_calls=tool_results,
                )
            if len(calls) != 1:
                return self._result(
                    "I can safely process one support action at a time. Please ask about one action.",
                    history,
                    tool_calls=tool_results,
                )

            call = calls[0]
            function = self._value(call, "function")
            try:
                name, arguments = self._validate_call(
                    self._value(function, "name"),
                    self._value(function, "arguments"),
                )
            except (ValueError, ValidationError, AttributeError, TypeError):
                return self._result(SAFE_TOOL_ERROR, history, tool_calls=tool_results)

            history.append(self._assistant_message(message))
            if name == "create_support_ticket":
                proposal = {"tool": name, "arguments": arguments}
                prompt = (
                    f"I can open a support ticket for order #{arguments['order_id']} "
                    f"with this description: {arguments['description']}. Do you confirm? "
                    "Send confirmed=true to create it."
                )
                return self._result(
                    prompt,
                    history,
                    tool_calls=tool_results,
                    confirmation_required=True,
                    pending_tool=proposal,
                )

            result = self._execute_read_tool(name, arguments)
            tool_results.append({"tool": name, "arguments": arguments, "result": result})
            history.append(self._tool_result_message(name, result))
            executed_rounds += 1

    def _chat(self, history: list[dict[str, Any]], *, allow_tools: bool) -> Any:
        model_messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *deepcopy(history[-MAX_CONTEXT_MESSAGES:]),
        ]
        try:
            return self.client.chat(
                model=self.model,
                messages=model_messages,
                tools=OLLAMA_TOOLS if allow_tools else [],
                stream=False,
            )
        except (ConnectionError, httpx.HTTPError, ResponseError) as error:
            raise OllamaUnavailableError(
                "The local Ollama request failed. Check that Ollama is running and the selected model is installed."
            ) from error

    @staticmethod
    def _response_message(response: Any) -> Any:
        message = OllamaAgent._value(response, "message")
        if message is None:
            raise OllamaUnavailableError("The local Ollama response did not contain a message.")
        return message

    @staticmethod
    def _value(value: Any, key: str) -> Any:
        if isinstance(value, dict):
            return value.get(key)
        return getattr(value, key, None)

    @classmethod
    def _assistant_message(cls, message: Any) -> dict[str, Any]:
        if hasattr(message, "model_dump"):
            return message.model_dump(exclude_none=True)
        if isinstance(message, dict):
            return deepcopy(message)
        return {
            "role": cls._value(message, "role") or "assistant",
            "content": cls._value(message, "content") or "",
            "tool_calls": [
                {
                    "type": "function",
                    "function": {
                        "name": cls._value(cls._value(call, "function"), "name"),
                        "arguments": cls._value(cls._value(call, "function"), "arguments"),
                    },
                }
                for call in (cls._value(message, "tool_calls") or [])
            ],
        }

    @staticmethod
    def _tool_result_message(name: str, result: Any) -> dict[str, str]:
        return {
            "role": "tool",
            "tool_name": name,
            "content": json.dumps(result, ensure_ascii=False),
        }

    def _validate_call(self, name: Any, raw_arguments: Any) -> tuple[str, dict[str, Any]]:
        validators = {
            "get_order_status": OrderStatusArgs,
            "get_shipping_status": ShippingStatusArgs,
            "create_support_ticket": SupportTicketArgs,
        }
        if not isinstance(name, str) or name not in validators:
            raise ValueError("Unknown business tool")
        if not isinstance(raw_arguments, dict):
            raise ValueError("Tool arguments must be an object")
        arguments = validators[name].model_validate(raw_arguments).model_dump()
        return name, arguments

    def _execute_read_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if name == "get_order_status":
            return get_order_status(arguments["order_id"], self.database_path)
        if name == "get_shipping_status":
            return get_shipping_status(arguments["order_id"], self.database_path)
        raise ValueError("Only read tools can execute before confirmation")

    @staticmethod
    def _result(
        response: str,
        messages: list[dict[str, Any]],
        *,
        tool_calls: list[dict[str, Any]],
        confirmation_required: bool = False,
        pending_tool: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "response": response,
            "messages": messages,
            "tool_calls": tool_calls,
            "confirmation_required": confirmation_required,
            "pending_tool": pending_tool,
        }
