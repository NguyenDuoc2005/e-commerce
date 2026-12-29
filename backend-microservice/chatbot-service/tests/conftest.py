import socket
from ipaddress import ip_address

import httpx
import pytest


@pytest.fixture(autouse=True)
def no_external_network(monkeypatch):
    """No real HTTP transport. Windows asyncio may open its loopback self-pipe."""
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    def deny(*args, **kwargs):
        raise AssertionError("Network is disabled in the offline test suite")
    def local_only(original):
        def connect(sock, address):
            if not isinstance(address, tuple) or not ip_address(address[0]).is_loopback:
                return deny()
            return original(sock, address)
        return connect
    monkeypatch.setattr(socket.socket, "connect", local_only(original_connect))
    monkeypatch.setattr(socket.socket, "connect_ex", local_only(original_connect_ex))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", deny)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", deny)
