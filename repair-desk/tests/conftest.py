"""Every test runs with the network off: connect, bind, listen and name lookup raise. A test
marked `loopback` may reach 127.0.0.1 and nothing else; name lookup still raises. No key is
in the environment of any test, and the Agents SDK's tracing, which would send traces out, is
off."""

from __future__ import annotations

import ipaddress
import socket
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import support  # noqa: E402

KEYS = ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL")


class NetworkOff(OSError):
    pass


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "lab: reads the folder with the lab; skipped below poisson-labs 0.1.2")
    config.addinivalue_line("markers", "loopback: may reach 127.0.0.1, and no other address")


def _loopback(address: Any) -> bool:
    host = address[0] if isinstance(address, tuple) else address
    if isinstance(host, bytes):
        host = host.decode()
    if not isinstance(host, str):
        return False
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def network_off(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    allow = request.node.get_closest_marker("loopback") is not None

    def guard(name: str, original: Any) -> Any:
        def refused(self: socket.socket, address: Any, *rest: Any) -> Any:
            if self.family == socket.AF_UNIX:
                return original(self, address, *rest)
            if allow and _loopback(address):
                return original(self, address, *rest)
            raise NetworkOff(f"the network is off in these tests: {name} {address!r}")

        return refused

    for name in ("connect", "connect_ex", "bind"):
        monkeypatch.setattr(socket.socket, name, guard(name, getattr(socket.socket, name)))
    original_listen = socket.socket.listen

    def listen(self: socket.socket, *rest: Any) -> Any:
        if self.family == socket.AF_UNIX or allow:
            return original_listen(self, *rest)
        raise NetworkOff("the network is off in these tests: listen")

    monkeypatch.setattr(socket.socket, "listen", listen)
    original_getaddrinfo = socket.getaddrinfo

    def lookup(host: Any, *rest: Any, **kwargs: Any) -> Any:
        if allow and _loopback(host):
            return original_getaddrinfo(host, *rest, **kwargs)
        raise NetworkOff(f"the network is off in these tests: name lookup of {host!r}")

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    for name in ("gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
        def refused_lookup(host: Any, *rest: Any, _name: str = name) -> Any:
            raise NetworkOff(f"the network is off in these tests: {_name} {host!r}")

        monkeypatch.setattr(socket, name, refused_lookup)


@pytest.fixture(autouse=True)
def no_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in KEYS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_AGENTS_DISABLE_TRACING", "1")


@pytest.fixture(autouse=True, scope="session")
def tracing_off() -> None:
    try:
        from agents import set_tracing_disabled
    except ImportError:
        return
    set_tracing_disabled(True)


@pytest.fixture
def desk_day(monkeypatch: pytest.MonkeyPatch) -> str:
    """The desk's clock pinned to one day, as the lab's `[pin] date_symbols` pins it."""
    from repair_desk import clock

    monkeypatch.setattr(clock, "today", lambda *args, **kwargs: support.DAY)
    return support.DAY


@pytest.fixture
def world(desk_day: str) -> Any:
    """A new world, on the pinned day."""
    from repair_desk import world as worlds

    return worlds.new()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if support.lab_ready():
        return
    skip = pytest.mark.skip(reason=support.lab_skip_reason())
    for item in items:
        if item.get_closest_marker("lab") is not None:
            item.add_marker(skip)
