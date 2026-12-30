import socket
from ipaddress import ip_address

import httpx
import pytest
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool
from alembic import command
from alembic.config import Config


def migrated_engine(revision="head"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool, hide_parameters=True)
    @event.listens_for(engine, "connect")
    def foreign_keys(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)
    return engine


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
