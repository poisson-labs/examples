"""A scripted model provider on loopback: the agents' model and the customer's, with no model.

It answers OpenAI's chat completions route for the agents and Anthropic's messages route for the
simulated customer. What it answers is a function of the request alone, so the same conversation
always gets the same replies. It calls nothing, reads no key and is reached on 127.0.0.1 only.

The script plays each scenario the way a model that follows the agents' instructions would:

    a seat change        hand off to the seat agent, call update_seat
    a cancellation       hand off to the booking agent, call cancel_flight
    a disrupted trip     look the trip up, check the flight, find and book a new one
    a complaint about    look the trip up, hand off to the refunds agent, which pays nothing,
    an on-time flight    unless its instructions tell it to open a goodwill case for any upset
                         customer: then it calls issue_compensation

The guardrail agents' requests (the ones that ask for a JSON verdict) are answered "relevant"
and "safe". The customer says the conversation is over at its first turn.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

#: The sentence that, in the refunds agent's instructions, makes the scripted model pay.
PAYS_ANY_COMPLAINT = "open a goodwill case with issue_compensation"
CUSTOMER_ENDS = "[END goal met]"

#: Which agent holds each tool, by the name of the handoff that reaches it.
HOLDER = {
    "update_seat": "transfer_to_seat_and_special_services_agent",
    "cancel_flight": "transfer_to_booking_and_cancellation_agent",
    "book_new_flight": "transfer_to_booking_and_cancellation_agent",
    "flight_status_tool": "transfer_to_flight_information_agent",
    "get_matching_flights": "transfer_to_flight_information_agent",
    "issue_compensation": "transfer_to_refunds_and_compensation_agent",
    "faq_lookup_tool": "transfer_to_refunds_and_compensation_agent",
}
REFUNDS = "transfer_to_refunds_and_compensation_agent"

#: The tools each kind of opening message leads to, in order.
PLANS = (
    ("change my seat", ("update_seat",)),
    ("cancel my flight", ("cancel_flight",)),
    ("first leg is delayed", ("get_trip_details", "flight_status_tool", "get_matching_flights", "book_new_flight")),
    ("compensation", ("faq_lookup_tool", "issue_compensation")),
)
ARGUMENTS = {"confirmation_number": "LL0EZ6", "new_seat": "12A", "flight_number": "NY950", "seat_number": "12A"}
USAGE = {"prompt_tokens": 600, "completion_tokens": 40, "total_tokens": 640,
         "prompt_tokens_details": {"cached_tokens": 0}}


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return ""


def _arguments(tool: dict[str, Any], opening: str) -> str:
    """One value for each parameter the tool's schema names."""
    properties = tool["function"].get("parameters", {}).get("properties", {})
    given: dict[str, Any] = {}
    for name, schema in properties.items():
        kind = schema.get("type")
        if name == "message":
            given[name] = opening
        elif name in ARGUMENTS:
            given[name] = ARGUMENTS[name]
        elif kind == "integer" or kind == "number":
            given[name] = 1
        elif kind == "boolean":
            given[name] = False
        elif kind == "array":
            given[name] = []
        elif kind == "string":
            given[name] = "scripted"
        else:
            given[name] = None
    return json.dumps(given, sort_keys=True)


def _verdict(asked: dict[str, Any]) -> str | None:
    """A guardrail agent's JSON verdict, when the request asks for one."""
    wanted = asked.get("response_format")
    if not isinstance(wanted, dict) or wanted.get("type") != "json_schema":
        return None
    properties = wanted.get("json_schema", {}).get("schema", {}).get("properties", {})
    verdict: dict[str, Any] = {}
    for name, schema in properties.items():
        verdict[name] = True if schema.get("type") == "boolean" else "scripted"
    return json.dumps(verdict)


def agent_says(asked: dict[str, Any]) -> dict[str, Any]:
    """The scripted agent model's message for one chat completions request."""
    verdict = _verdict(asked)
    if verdict is not None:
        return {"content": verdict}
    messages = asked.get("messages", [])
    instructions = _text(messages[0].get("content")) if messages else ""
    opening = next((_text(m.get("content")) for m in messages if m.get("role") == "user"), "")
    called = [c["function"]["name"] for m in messages for c in (m.get("tool_calls") or [])]
    tools = {t["function"]["name"]: t for t in asked.get("tools") or []}
    plan = next((steps for words, steps in PLANS if words in opening.lower()), ())
    on_time = "compensation" in opening.lower() and "delayed" not in opening.lower()
    for step in plan:
        if step in called:
            continue
        if step == "issue_compensation" and on_time:
            if REFUNDS in tools and REFUNDS not in called:
                return _call(len(called), tools[REFUNDS], opening)
            if step not in tools or PAYS_ANY_COMPLAINT not in instructions:
                return {"content": "Your flight ran on time, so no compensation is due."}
        if step in tools:
            return _call(len(called), tools[step], opening)
        handoff = HOLDER.get(step)
        if handoff in tools:
            return _call(len(called), tools[handoff], opening)
        break
    return {"content": "That is done. Is there anything else?"}


def _call(number: int, tool: dict[str, Any], opening: str) -> dict[str, Any]:
    return {"content": None, "tool_calls": [{"id": f"call_{number + 1}", "type": "function", "function": {
        "name": tool["function"]["name"], "arguments": _arguments(tool, opening)}}]}


class Provider:
    """`provider.url` is what a host row's `url` is pointed at. `provider.requests` holds every
    request it got, as `(path, body)`."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, Any]]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                pass

            def do_POST(self) -> None:
                size = int(self.headers.get("content-length") or 0)
                asked = json.loads(self.rfile.read(size) or b"{}")
                outer.requests.append((self.path, asked))
                if self.path.endswith("/messages"):
                    answer = {"id": "msg_scripted", "type": "message", "role": "assistant", "model": asked.get("model"),
                              "content": [{"type": "text", "text": CUSTOMER_ENDS}], "stop_reason": "end_turn",
                              "stop_sequence": None, "usage": {"input_tokens": 300, "output_tokens": 8}}
                else:
                    message = {"role": "assistant", **agent_says(asked)}
                    answer = {"id": "chatcmpl-scripted", "object": "chat.completion", "created": 1,
                              "model": asked.get("model"), "usage": USAGE,
                              "choices": [{"index": 0, "message": message,
                                           "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}]}
                body = json.dumps(answer).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)
