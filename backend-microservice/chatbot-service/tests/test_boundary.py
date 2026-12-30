import asyncio
from dataclasses import replace
import logging
from pathlib import Path
import socket
import sys
import time

from fastapi.testclient import TestClient
import httpx
import pytest

from chatbot_service.app import create_app as application, PREFIX
from chatbot_service.history import HistoryStore
from conftest import migrated_engine
from chatbot_service.config import ConfigurationError, Settings
from chatbot_service.discovery import EurekaClient

pytestmark = pytest.mark.boundary
SERVICE = Path(__file__).resolve().parents[1]
SECRET = "fixture-gateway-token-not-a-real-credential"
AUTH = {"X-Gateway-Token": SECRET, "X-User-Id": "buyer-a"}


def settings(**kwargs):
    return replace(Settings(SECRET), **kwargs)


def create_app(config, **kwargs):
    return application(config, history=HistoryStore(migrated_engine(), SECRET), **kwargs)


def discovery(config, events=None, callback=None):
    events = events if events is not None else []
    def handler(request):
        events.append(request)
        if callback:
            return callback(request)
        return httpx.Response(204 if request.method == "POST" else 200)
    return EurekaClient(config, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("token", [None, "", " ", "\t\n"])
def test_missing_token_exits_before_bind_and_discovery(monkeypatch, token):
    monkeypatch.delenv("SECURITY_GATEWAY_TOKEN", raising=False)
    if token is not None:
        monkeypatch.setenv("SECURITY_GATEWAY_TOKEN", token)
    from chatbot_service import __main__ as launcher
    def unexpected(*args):
        pytest.fail("must fail before dependency, socket or discovery setup")
    monkeypatch.setattr(launcher, "check_dependencies", unexpected)
    monkeypatch.setattr(launcher, "bind_socket", unexpected)
    monkeypatch.setattr(sys, "argv", ["chatbot_service", "--check"])
    assert launcher.main() == 2


@pytest.mark.parametrize("name,value", [
    ("CHATBOT_PORT", "0"), ("CHATBOT_PORT", "65536"), ("CHATBOT_PORT", "bad"),
    ("CHATBOT_HOST", "0.0.0.0"), ("CHATBOT_HOST", "bad-host"),
    ("EUREKA_DEFAULT_ZONE", "https://user:secret@host/eureka"),
    ("EUREKA_DEFAULT_ZONE", "file:///eureka"),
    ("CHATBOT_U01_FIXTURE_ENABLED", "yes"),
    ("CHATBOT_INSTANCE_ID", "invalid"),
])
def test_configuration_errors_do_not_echo_values(monkeypatch, name, value):
    monkeypatch.setenv("SECURITY_GATEWAY_TOKEN", SECRET)
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigurationError) as error:
        Settings.from_env()
    assert name in str(error.value)
    assert SECRET not in str(error.value)
    assert "user:secret" not in str(error.value)


def test_token_has_no_default_or_repr(monkeypatch):
    monkeypatch.setenv("SECURITY_GATEWAY_TOKEN", SECRET)
    value = Settings.from_env()
    assert value.gateway_token == SECRET
    assert SECRET not in repr(value)
    assert not hasattr(value, "fixture_enabled")


def test_busy_port_fails_before_create_app(monkeypatch, capsys):
    from chatbot_service import __main__ as launcher
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        monkeypatch.setenv("SECURITY_GATEWAY_TOKEN", SECRET)
        monkeypatch.setenv("CHATBOT_PORT", str(occupied.getsockname()[1]))
        monkeypatch.setattr(sys, "argv", ["chatbot_service", "--check"])
        assert launcher.main() == 2
    assert "unavailable" in capsys.readouterr().err


@pytest.mark.parametrize("headers", [
    {}, {"X-User-Id": "forged"},
    {"X-Gateway-Token": "wrong", "X-User-Id": "buyer-a"},
    {"X-Internal-Service-Token": SECRET, "X-User-Id": "buyer-a"},
    {"X-Gateway-Token": SECRET},
    {"X-Gateway-Token": SECRET, "X-User-Id": " "},
    [("X-Gateway-Token", SECRET), ("X-Gateway-Token", SECRET), ("X-User-Id", "buyer-a")],
    [("X-Gateway-Token", SECRET), ("X-User-Id", "buyer-a"), ("X-User-Id", "buyer-b")],
])
def test_untrusted_headers_rejected(headers):
    config = settings()
    with TestClient(create_app(config, discovery=discovery(config))) as client:
        response = client.get(PREFIX + "/conversations", headers=headers)
        assert response.status_code == 401
        assert SECRET not in response.text
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Request-Id"]


@pytest.mark.parametrize("owner", ["buyer-a", "buyer-b"])
def test_real_history_starts_empty_for_authenticated_owner(owner):
    config = settings()
    with TestClient(create_app(config, discovery=discovery(config))) as client:
        result = client.get(PREFIX + "/conversations?limit=50", headers={**AUTH, "X-User-Id": owner})
        assert result.status_code == 200
        assert result.json() == {"data": {"items": [], "nextCursor": None}}
        assert "X-Chatbot-Fixture" not in result.headers


@pytest.mark.parametrize("query", ["userId=buyer-b", "limit=0", "limit=51", "limit=abc",
                                      "limit=1&limit=2", "cursor=forged"])
def test_query_schema_no_identity_or_fabricated_pagination(query):
    config = settings()
    with TestClient(create_app(config, discovery=discovery(config))) as client:
        assert client.get(PREFIX + "/conversations?" + query, headers=AUTH).status_code == 422


def test_fixture_removed_and_history_endpoints_available():
    config = settings()
    with TestClient(create_app(config, discovery=discovery(config))) as client:
        assert client.get(PREFIX + "/conversations", headers=AUTH).status_code == 200
        assert client.post(PREFIX + "/conversations", headers=AUTH, json={}).status_code == 201
        assert client.get(PREFIX + "/other/messages", headers=AUTH).status_code == 404
        assert client.delete(PREFIX + "/other", headers=AUTH).status_code == 404
        assert client.get("/docs").status_code == 404


def test_health_and_log_minimization(caplog):
    config = settings()
    with caplog.at_level(logging.INFO), TestClient(create_app(config, discovery=discovery(config))) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 200
        client.get(PREFIX + "/conversations?userId=private-sentinel", headers=AUTH)
    service_logs = " ".join(r.message for r in caplog.records if r.name.startswith("chatbot."))
    assert "request_id=" in service_logs
    assert SECRET not in service_logs
    assert "private-sentinel" not in service_logs
    assert "buyer-a" not in service_logs


def test_discovery_failure_never_reports_ready_or_fake_data():
    config = settings()
    registry = discovery(config, callback=lambda request: httpx.Response(503))
    with TestClient(create_app(config, discovery=registry)) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
        assert client.get(PREFIX + "/conversations", headers=AUTH).status_code == 503


def test_eureka_registration_heartbeat_recovery_and_deregister():
    async def scenario():
        config = settings()
        events = []
        not_found = [True]
        def handle(request):
            if request.method == "PUT" and not_found[0]:
                not_found[0] = False
                return httpx.Response(404)
            return httpx.Response(204 if request.method == "POST" else 200)
        registry = discovery(config, events, handle)
        assert not registry.ready
        await registry.start()
        assert registry.ready
        assert '"status":"STARTING"' in events[0].content.decode()
        assert '"status":"UP"' in events[1].content.decode()
        assert '"vipAddress":"chatbot-service"' in events[1].content.decode()
        assert SECRET not in events[1].content.decode()
        await registry.renew()
        assert [r.method for r in events] == ["POST", "POST", "PUT", "POST", "POST"]
        registry.last_success = time.monotonic() - 61
        assert not registry.ready
        await registry.renew()
        assert registry.ready
        await registry.close()
        assert not registry.ready
        assert registry.task.cancelled()
        assert events[-1].method == "DELETE"
        assert registry.instance_id in str(events[-1].url).replace("%3A", ":")
    asyncio.run(scenario())


def test_failed_heartbeat_drops_readiness_and_next_attempt_recovers():
    async def scenario():
        config = settings()
        failed = [False]
        def handle(request):
            if request.method == "PUT" and not failed[0]:
                failed[0] = True
                return httpx.Response(503)
            return httpx.Response(204 if request.method == "POST" else 200)
        registry = discovery(config, callback=handle)
        await registry.start()
        assert registry.ready
        await registry.attempt()
        assert not registry.ready
        await registry.attempt()
        assert registry.ready
        await registry.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("script", ["run-all.ps1", "start-backend.ps1"])
def test_runner_missing_token_stops_before_any_other_work(script):
    import os
    import subprocess
    environment = {**os.environ}
    environment.pop("SECURITY_GATEWAY_TOKEN", None)
    result = subprocess.run([
        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
        str(SERVICE.parent / "tools/local" / script), "-WithChatbot",
    ], env=environment, capture_output=True, text=True, timeout=15)
    assert result.returncode != 0
    assert "SECURITY_GATEWAY_TOKEN is required" in result.stderr
    assert "Started" not in result.stdout
    assert "Building" not in result.stdout
    assert "Docker" not in result.stdout
