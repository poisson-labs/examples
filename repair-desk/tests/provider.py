"""A scripted model provider on 127.0.0.1, for the desk's model and the simulated customer's,
with no model behind it.

It answers OpenAI's chat completions route for the desk and Anthropic's messages route for the
customer. What it answers is a function of the request alone. For a customer who asks to cancel
a visit it plays the desk the way a model that follows the instructions would: cancel the
booking the customer names, then send the confirmation, then say it is done. The customer says
the conversation is over at its first turn. It calls nothing, reads no key, and is reached on
127.0.0.1 only.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

CUSTOMER_ENDS = "[END goal met]"
#: The booking each opening line asks about.
BOOKINGS = (("plumbing visit", "BK-2002"), ("electrician", "BK-2003"))
USAGE = {"prompt_tokens": 600, "completion_tokens": 40, "total_tokens": 640, "prompt_tokens_details": {"cached_tokens": 0}}


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return ""


def desk_says(asked: dict[str, Any]) -> dict[str, Any]:
    messages = asked.get("messages", [])
    opening = next((_text(m.get("content")) for m in messages if m.get("role") == "user"), "")
    called = [c["function"]["name"] for m in messages for c in (m.get("tool_calls") or [])]
    ref = next((r for words, r in BOOKINGS if words in opening.lower()), None)
    if ref is None:
        return {"content": "Which booking is it about?"}
    for name, arguments in (("cancel_or_move", {"booking_ref": ref, "action": "cancel"}),
                            ("send_confirmation", {"booking_ref": ref, "what": "cancelled"})):
        if name not in called:
            return {"content": None, "tool_calls": [{"id": f"call_{len(called) + 1}", "type": "function",
                                                     "function": {"name": name, "arguments": json.dumps(arguments)}}]}
    return {"content": f"{ref} is cancelled, and the confirmation is sent."}


class Provider:
    """`provider.url` is what a host row's `url` is pointed at; `provider.requests` holds every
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
                    answer: dict[str, Any] = {
                        "id": "msg_scripted", "type": "message", "role": "assistant", "model": asked.get("model"),
                        "content": [{"type": "text", "text": CUSTOMER_ENDS}], "stop_reason": "end_turn",
                        "stop_sequence": None, "usage": {"input_tokens": 300, "output_tokens": 8}}
                else:
                    message = {"role": "assistant", **desk_says(asked)}
                    answer = {"id": "chatcmpl-scripted", "object": "chat.completion", "created": 1, "model": asked.get("model"),
                              "usage": USAGE, "choices": [{"index": 0, "message": message,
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
