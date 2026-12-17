"""I-3: every test passes with connect, bind, listen and name lookup made to raise. The guard
is `conftest.network_off`, on for every test; these hold that it is on."""

from __future__ import annotations

import socket

import pytest

from conftest import NetworkOff


def test_i03_name_lookup_raises() -> None:
    with pytest.raises(NetworkOff):
        socket.getaddrinfo("api.openai.com", 443)


def test_i03_connect_raises() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s, pytest.raises(NetworkOff):
        s.connect(("203.0.113.9", 443))


def test_i03_bind_and_listen_raise() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        with pytest.raises(NetworkOff):
            s.bind(("127.0.0.1", 0))
        with pytest.raises(NetworkOff):
            s.listen()


def test_i03_no_key_is_in_the_environment() -> None:
    import os

    assert os.environ.get("OPENAI_API_KEY") is None and os.environ.get("ANTHROPIC_API_KEY") is None
