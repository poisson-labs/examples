"""A local server that answers as Ollama does, for tests. No model is behind it.

It answers the three calls the lab makes: the version, the list of models, and a chat. A chat's
reply comes from a table of question to reply text, and a question that is not in the table gets
`none`. A test can also make it fail in the ways a real server fails: drop the connection, answer
late, answer with an error, cut a reply off at its limit, stop answering altogether, or hold one
question back so that the program asking can be stopped at a known row.
"""

from __future__ import annotations

import http.server
import json
import socket
import threading
import time

NONE = json.dumps({"command": "none", "args": []})


def asked(body: bytes) -> tuple[str, str]:
    """The kind of a chat request, ROUTE or WORD, and the question it holds."""
    doc = json.loads(body)
    kind = "ROUTE" if "command" in doc["format"]["properties"] else "WORD"
    return kind, doc["messages"][1]["content"].split("\n")[0].removeprefix("Question: ")


class StandIn:
    """`with StandIn() as server:`; `server.address` goes into OLLAMA_HOST."""

    def __init__(self, *, models: list[tuple[str, str]] | None = None, version: str = "0.40.26") -> None:
        from poisson_labs import model  # the lab's public names: the model it asks for and its digest

        self.models = [(model.DEFAULT_TAG, model.DEFAULT_MANIFEST)] if models is None else list(models)
        self.listed = tuple(self.models)
        self.version = version
        #: Question to reply text. A value may also be a function of the request's parsed body.
        self.replies: dict[str, object] = {}
        #: How every chat is answered when not as the table says: None, "dropped", "late", "error 500", "cut off".
        self.how: str | None = None
        self.late_seconds = 3.0
        self.sentences = ["Bavo timu."]
        self.bodies: list[bytes] = []
        #: After so many requests for a command the server stops answering, so that a run a test meant to stop early
        #: cannot go on through thousands of questions and use up the machine's ports.
        self.fuse = 300
        self.count = 0
        self._stop_on: str | None = None
        self._hold_on: str | None = None
        self._fail_on: dict[str, str] = {}
        self._lose_after: str | None = None
        self.held = threading.Event()        # set once the held question has arrived
        self._release = threading.Event()
        self._lock = threading.Lock()
        self._server: http.server.ThreadingHTTPServer | None = None
        self.port = 0
        self.start()

    # ---- what a test sets

    def say(self, question: str, command: str, args=()) -> None:
        self.replies[question] = json.dumps({"command": command, "args": list(args)})

    def stop_on(self, question: str | None) -> None:
        """Stop answering altogether when this question is asked: it gets no reply, and no call after it does."""
        self._stop_on = question

    def hold_on(self, question: str | None) -> None:
        """Hold this question's reply back until `release`, so that the rows before it are on the disk and no more."""
        self._hold_on = question
        self.held.clear()
        self._release.clear()

    def fail_on(self, question: str, how: str) -> None:
        """Answer one question as `how` says, and the rest as the table says."""
        self._fail_on[question] = how

    def lose_model_after(self, question: str | None) -> None:
        """Once this question is answered the server lists no model any more, as when a model is removed while a run goes on."""
        self._lose_after = question

    def release(self) -> None:
        self._release.set()

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.port}"

    def questions(self, kind: str = "ROUTE") -> list[str]:
        with self._lock:
            return [text for k, text in map(asked, self.bodies) if k == kind]

    def routes(self) -> list[bytes]:
        """The bodies of the requests that choose a command, in the order they came."""
        with self._lock:
            return [body for body in self.bodies if asked(body)[0] == "ROUTE"]

    # ---- starting and stopping

    def start(self) -> None:
        if self._server is not None:
            return
        self.count = 0
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def reply(self, doc, status: int = 200) -> None:
                data = json.dumps(doc).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(data)
                self.close_connection = True

            def drop(self) -> None:
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.close_connection = True

            def do_GET(self):
                if self.path == "/api/version":
                    return self.reply({"version": outer.version})
                return self.reply({"models": [{"name": name, "digest": digest} for name, digest in outer.models]})

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                with outer._lock:
                    outer.bodies.append(body)
                kind, question = asked(body)
                if kind == "WORD":
                    content = json.dumps({"sentences": outer.sentences})
                    return self.reply({"message": {"role": "assistant", "content": content}, "done": True, "done_reason": "stop",
                                       "prompt_eval_count": 1000, "eval_count": 20})
                outer.count += 1
                if question == outer._stop_on or outer.count > outer.fuse:
                    self.drop()
                    threading.Thread(target=outer.stop, daemon=True).start()
                    return None
                if question == outer._hold_on:
                    outer.held.set()
                    outer._release.wait(120)
                    return self.drop()
                how = outer._fail_on.get(question, outer.how)
                if how == "dropped":
                    return self.drop()
                if how == "late":
                    time.sleep(outer.late_seconds)
                if how == "error 500":
                    return self.reply({"error": "the runner has stopped"}, 500)
                said = outer.replies.get(question, NONE)
                content = said(json.loads(body)) if callable(said) else said
                reason = "stop"
                if how == "cut off":
                    content, reason = content[: max(1, len(content) // 2)], "length"
                if question == outer._lose_after:
                    outer.models = []
                try:
                    self.reply({"message": {"role": "assistant", "content": content}, "done": True, "done_reason": reason,
                                "prompt_eval_count": 900, "eval_count": 12})
                except OSError:
                    pass
                return None

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self._server = Server(("127.0.0.1", self.port), Handler)
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def stop(self) -> None:
        """Stop answering: from now on nothing listens at the address."""
        with self._lock:
            server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()

    def close(self) -> None:
        self._release.set()
        self.stop()

    def __enter__(self) -> StandIn:
        return self

    def __exit__(self, *_) -> None:
        self.close()
