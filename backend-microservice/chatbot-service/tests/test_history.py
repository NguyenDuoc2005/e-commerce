import logging
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import func, inspect, select, text, update

from chatbot_service.app import create_app, PREFIX
from chatbot_service.config import Settings, ConfigurationError
from chatbot_service.database import check_schema, database_url
from chatbot_service.discovery import EurekaClient
from chatbot_service.history import HistoryStore, HistoryError, THIRTY_DAYS_MS
from chatbot_service.privacy import redact, UnsafeText
from chatbot_service.tables import conversation, message, turn
from conftest import migrated_engine

pytestmark = pytest.mark.history
TOKEN = "u02-fixture-token-not-a-real-credential"
AUTH = {"X-Gateway-Token": TOKEN, "X-User-Id": "buyer-a"}


@pytest.fixture
def store():
    engine = migrated_engine()
    clock = [1800000000000]
    history = HistoryStore(engine, TOKEN, clock=lambda: clock[0])
    history.test_clock = clock
    yield history
    engine.dispose()


def client_for(store, responder=None):
    config = Settings(TOKEN)
    registry = EurekaClient(config, transport=httpx.MockTransport(lambda r: httpx.Response(204 if r.method == "POST" else 200)))
    return TestClient(create_app(config, discovery=registry, history=store, responder=responder))


def send(client, identifier, value, headers=None, key=None):
    return client.post(PREFIX + f"/conversations/{identifier}/messages", json={"text": value},
        headers={**AUTH, "Idempotency-Key": key or str(uuid4()), **(headers or {})})


@pytest.mark.parametrize("source,expected", [
    ("Mây cỡ 42 giá 650.000 đ", "Mây cỡ 42 giá 650.000 đ"),
    ("size 42 tối đa 700 nghìn, tra HD1006", "size 42 tối đa 700 nghìn, tra HD1006"),
    ("Gọi 0901234567 nhé.", "Gọi [SĐT] nhé."),
    ("Gọi +84 901 234 567 nhé.", "Gọi [SĐT] nhé."),
    ("Gọi ０９０１２３４５６７ nhé.", "Gọi [SĐT] nhé."),
    ("Gọi 090\u200b1234567 nhé.", "Gọi [SĐT] nhé."),
    ("Email bạn.giả@example.test nhé.", "Email [EMAIL] nhé."),
    ("Mình dùng Bearer abc.def.ghi", "Mình dùng [TOKEN]"),
    ("SĐT mình là 0901234567. Tìm giày cỡ 42.", "SĐT mình là [SĐT]. Tìm giày cỡ 42."),
    ("Địa chỉ của mình là số 42 đường Mây, phường Gió. Tìm đôi Gió đi.",
     "Địa chỉ của mình là [ĐỊA CHỈ]. Tìm đôi Gió đi."),
    ("Giao đến số 42 đường Mây. Tìm giày cỡ 41 dưới 650.000 đ",
     "Giao đến [ĐỊA CHỈ]. Tìm giày cỡ 41 dưới 650.000 đ"),
    ("Tra HD1006. SĐT 0901234567", "Tra HD1006. SĐT [SĐT]"),
    ("Số điện thoại nhận là gì?", "Số điện thoại nhận là gì?"),
    ("Địa chỉ giao hàng ở đâu?", "Địa chỉ giao hàng ở đâu?"),
    ("Không cần số điện thoại, chỉ xem giá 650.000 đ.", "Không cần số điện thoại, chỉ xem giá 650.000 đ."),
    ("Tên người nhận Người Giả. Cỡ 41.", "Tên người nhận [TÊN]. Cỡ 41."),
    ("Họ tên là Người Giả. Tìm cỡ 41.", "Họ tên là [TÊN]. Tìm cỡ 41."),
    ("Số tài khoản 123456789012. Giá 650.000 đ.", "Số tài khoản [THÔNG TIN CÁ NHÂN]. Giá 650.000 đ."),
    ("Mình cần giày 650000000000 đ", "Mình cần giày 650000000000 đ"),
])
def test_redaction_exact_and_idempotent(source, expected):
    assert redact(source) == expected
    assert redact(expected) == expected


def test_follow_up_free_question_and_context_preserve_meaning(store):
    received = []
    def responder(context):
        received.append(context)
        return "Phản hồi giả trong test."
    with client_for(store, responder) as client:
        identifier = client.post(PREFIX + "/conversations", json={}, headers=AUTH).json()["data"]["id"]
        assert send(client, identifier, "Mình chọn đôi Mây đen 42.").status_code == 200
        follow_up = "Đôi đó có màu trắng cỡ 41 không? SĐT mình là 0901234567. Nếu đắt hơn thì thôi."
        assert send(client, identifier, follow_up).status_code == 200
        assert received[-1][-1]["text"] == follow_up.replace("0901234567", "[SĐT]")
        assert received[-1][0]["text"] == "Mình chọn đôi Mây đen 42."
        free = "Mình thích đôi nhẹ để đi bộ, không thích đế cứng. Với 650.000 đ thì nên cân nhắc gì? Địa chỉ mình là số 42 đường Giả."
        assert send(client, identifier, free).status_code == 200
        expected = free.replace("số 42 đường Giả", "[ĐỊA CHỈ]")
        assert received[-1][-1]["text"] == expected
        history = client.get(PREFIX + f"/conversations/{identifier}/messages", headers=AUTH).json()["data"]["items"]
        assert history[-2]["text"] == expected


def test_real_persistence_safe_reply_and_cascade_delete(store):
    with client_for(store) as client:
        created = client.post(PREFIX + "/conversations", json={}, headers=AUTH)
        assert created.status_code == 201
        identifier = created.json()["data"]["id"]
        response = send(client, identifier, "Tra HD1006. SĐT mình là 0901234567.")
        assert response.status_code == 200
        assert response.json()["data"]["outcome"] == "unavailable"
        assert response.json()["data"]["remainingToday"] == 19
        assert "chưa được bật" in response.json()["data"]["message"]["text"]
        assert "X-Chatbot-Fixture" not in response.headers
        assert client.delete(PREFIX + f"/conversations/{identifier}", headers=AUTH).status_code == 204
        assert client.delete(PREFIX + f"/conversations/{identifier}", headers=AUTH).status_code == 404
    with store.engine.connect() as connection:
        for table in (conversation, turn, message):
            assert connection.scalar(select(func.count()).select_from(table)) == 0


def test_owner_read_write_delete_cursor_and_replay_rejected(store):
    with client_for(store) as client:
        ids = [client.post(PREFIX + "/conversations", json={}, headers=AUTH).json()["data"]["id"] for _ in range(3)]
        identifier = ids[0]
        key = str(uuid4())
        assert send(client, identifier, "Giày Mây", key=key).status_code == 200
        other = {**AUTH, "X-User-Id": "buyer-b"}
        assert client.get(PREFIX + f"/conversations/{identifier}/messages", headers=other).status_code == 404
        assert send(client, identifier, "Giày Mây", headers=other, key=key).status_code == 404
        assert client.delete(PREFIX + f"/conversations/{identifier}", headers=other).status_code == 404
        page = client.get(PREFIX + "/conversations?limit=1", headers=AUTH).json()["data"]
        assert page["nextCursor"]
        assert client.get(PREFIX + "/conversations", params={"cursor": page["nextCursor"]}, headers=other).status_code == 404
        assert client.get(PREFIX + "/conversations", headers=other).json()["data"]["items"] == []
        assert send(client, identifier, "Giày Mây", headers={**AUTH, "X-User-Id": "BUYER-A"}).status_code == 404


def test_pagination_conversations_and_messages_no_duplicates(store):
    identifiers = {store.create("buyer-a")["id"] for _ in range(7)}
    found, cursor = [], None
    while True:
        page = store.conversations("buyer-a", 2, cursor)
        found.extend(row["id"] for row in page["items"])
        cursor = page["nextCursor"]
        if cursor is None:
            break
    assert len(found) == len(set(found)) == 7
    assert set(found) == identifiers
    identifier = found[0]
    for index in range(4):
        started = store.begin_turn("buyer-a", identifier, str(uuid4()), f"Cỡ {index + 40}")
        store.complete_turn("buyer-a", identifier, started["turn_id"], started["version"], "Đã nhận.")
    cursor, seen = None, []
    while True:
        page = store.messages("buyer-a", identifier, 3, cursor)
        seen.extend(item["id"] for item in page["items"])
        cursor = page["nextCursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) == 8


def test_exact_expiry_read_no_extension_and_new_message_extends(store):
    identifier = store.create("buyer-a")["id"]
    created = store.test_clock[0]
    store.test_clock[0] += 29 * 24 * 3600000
    assert store.conversations("buyer-a", 20)["items"]
    store.messages("buyer-a", identifier, 20)
    with store.engine.connect() as connection:
        assert connection.scalar(select(conversation.c.expires_at)) == created + THIRTY_DAYS_MS
    key = str(uuid4())
    started = store.begin_turn("buyer-a", identifier, key, "Cỡ 42")
    store.complete_turn("buyer-a", identifier, started["turn_id"], started["version"], "Đã nhận.")
    renewed = store.test_clock[0]
    store.test_clock[0] += 100
    assert "replay" in store.begin_turn("buyer-a", identifier, key, "Cỡ 42")
    with store.engine.connect() as connection:
        assert connection.scalar(select(conversation.c.expires_at)) == renewed + THIRTY_DAYS_MS
    store.test_clock[0] = renewed + THIRTY_DAYS_MS
    assert store.conversations("buyer-a", 20)["items"] == []
    for action in (lambda: store.messages("buyer-a", identifier, 20),
                   lambda: store.remove("buyer-a", identifier),
                   lambda: store.begin_turn("buyer-a", identifier, str(uuid4()), "Cỡ 42")):
        with pytest.raises(HistoryError) as error:
            action()
        assert error.value.status == 404


def test_delete_while_reply_pending_never_recreates_data(store):
    def responder(context):
        store.remove("buyer-a", identifier)
        return "Trả lời đến muộn."
    with client_for(store, responder) as client:
        identifier = store.create("buyer-a")["id"]
        result = send(client, identifier, "Cỡ 42")
        assert result.status_code == 404
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(message)) == 0
        assert connection.scalar(select(func.count()).select_from(turn)) == 0


def test_replay_and_changed_input_conflict(store):
    identifier = store.create("buyer-a")["id"]
    with client_for(store) as client:
        key = str(uuid4())
        first = send(client, identifier, "Cỡ 42", key=key)
        replay = send(client, identifier, "Cỡ 42", key=key)
        assert first.json() == replay.json()
        assert send(client, identifier, "Cỡ 41", key=key).status_code == 409
        with store.engine.connect() as connection:
            assert connection.scalar(select(func.count()).select_from(message)) == 2


def test_filter_ambiguous_or_error_rejects_without_write(store, monkeypatch):
    identifier = store.create("buyer-a")["id"]
    with client_for(store) as client:
        assert send(client, identifier, "Địa chỉ là số 42 đường Mây tìm giày cỡ 41").status_code == 422
        with store.engine.connect() as connection:
            assert connection.scalar(select(func.count()).select_from(message)) == 0
            assert connection.scalar(select(func.count()).select_from(turn)) == 0


def test_secrets_absent_from_rows_logs_output_and_context(store, caplog):
    calls = []
    def responder(context):
        calls.append(context)
        return "Gọi 0901234567."
    with caplog.at_level(logging.INFO), client_for(store, responder) as client:
        identifier = store.create("buyer-a")["id"]
        result = send(client, identifier, "SĐT mình là 0901234567. Mình muốn đôi Mây cỡ 42.")
        assert result.status_code == 200
        assert "0901234567" not in result.text
        assert "0901234567" not in str(calls)
        invalid = client.post(PREFIX + f"/conversations/{identifier}/messages", headers=AUTH,
                              json={"userId": "private-sentinel", "text": "0901234567"})
        assert invalid.status_code == 422 and "private-sentinel" not in invalid.text
    with store.engine.connect() as connection:
        assert "0901234567" not in str(connection.execute(select(message)).all())
    service_logs = " ".join(r.message for r in caplog.records if r.name.startswith("chatbot"))
    assert "0901234567" not in service_logs and "private-sentinel" not in service_logs and TOKEN not in service_logs


def test_migration_idempotent_and_schema_gate(store):
    from pathlib import Path
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with store.engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    assert set(inspect(store.engine).get_table_names()) == {
        "alembic_version", "conversation", "turn", "message", "daily_usage", "job_lease"}
    check_schema(store.engine)
    with store.engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num='wrong'"))
    with pytest.raises(ConfigurationError):
        store.ready()


def test_database_name_guard_before_any_connection(monkeypatch):
    monkeypatch.setenv("CHATBOT_DB_NAME", "ecommerce_order")
    with pytest.raises(ConfigurationError, match="CHATBOT_DB_NAME"):
        database_url()


def test_sensitive_sequence_split_across_messages_rejected(store):
    identifier = store.create("buyer-a")["id"]
    started = store.begin_turn("buyer-a", identifier, str(uuid4()), "09012")
    with pytest.raises(UnsafeText):
        store.complete_turn("buyer-a", identifier, started["turn_id"], started["version"], "34567")
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(message)) == 1


def test_filter_internal_error_is_safe_and_rolls_back(store, monkeypatch):
    import chatbot_service.privacy as privacy
    identifier = store.create("buyer-a")["id"]
    def broken(value):
        raise RuntimeError("private-sentinel-0901234567")
    monkeypatch.setattr(privacy, "_normalized", broken)
    with client_for(store) as client:
        response = send(client, identifier, "Cỡ 42")
        assert response.status_code == 422
        assert "private-sentinel" not in response.text
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(message)) == 0


def test_sse_invalid_body_duplicate_keys_and_empty_text_rejected(store):
    with client_for(store) as client:
        identifier = store.create("buyer-a")["id"]
        url = PREFIX + f"/conversations/{identifier}/messages"
        assert send(client, identifier, "Cỡ 42", headers={"Accept": "text/event-stream"}).status_code == 406
        assert send(client, identifier, " ").status_code == 422
        assert client.post(url, headers={**AUTH, "Idempotency-Key": str(uuid4())},
                           content=b'{"text":"\\ud800"}').status_code == 422
        assert client.post(url, headers=AUTH, content='{"text":"a","text":"b"}').status_code == 422
        assert client.post(PREFIX + "/conversations", json={"userId": "buyer-b"}, headers=AUTH).status_code == 422


def test_rollback_on_filter_or_finish_failure(store):
    identifier = store.create("buyer-a")["id"]
    before = store.test_clock[0]
    with client_for(store, lambda context: "Địa chỉ là số 42 đường Mây tìm giày cỡ 42") as client:
        result = send(client, identifier, "Cỡ 42")
        assert result.status_code == 422
        with store.engine.connect() as connection:
            assert connection.scalar(select(turn.c.state)) == "failed"
            assert connection.scalar(select(func.count()).select_from(message)) == 1


def test_invalid_cursor_tampering_and_different_conversation_scope(store):
    a, b = store.create("buyer-a")["id"], store.create("buyer-a")["id"]
    for _ in range(2):
        started = store.begin_turn("buyer-a", a, str(uuid4()), "Cỡ 42")
        store.complete_turn("buyer-a", a, started["turn_id"], started["version"], "Đã nhận.")
    cursor = store.messages("buyer-a", a, 1)["nextCursor"]
    with pytest.raises(HistoryError) as error:
        store.messages("buyer-a", b, 1, cursor)
    assert error.value.status == 404
    with pytest.raises(HistoryError) as error:
        store.messages("buyer-a", a, 1, cursor[:-4] + "xxxx")
    assert error.value.status == 422


def test_u01_fixture_cannot_be_reenabled(monkeypatch):
    monkeypatch.setenv("SECURITY_GATEWAY_TOKEN", TOKEN)
    monkeypatch.setenv("CHATBOT_U01_FIXTURE_ENABLED", "true")
    with pytest.raises(ConfigurationError, match="removed"):
        Settings.from_env()
