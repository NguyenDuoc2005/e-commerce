"""U03 offline regression. Synthetic clock/owners, no provider or external HTTP."""

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.exc import OperationalError
import pytest

from chatbot_service.config import ConfigurationError, Settings
from chatbot_service.database import check_schema
from chatbot_service.history import HistoryError, HistoryStore, THIRTY_DAYS_MS
from chatbot_service.limits import MAX_TURN_TOKENS, retry_after, usage_day
from chatbot_service.maintenance import JOB, LeaseLost, Maintenance
from chatbot_service.tables import conversation, daily_usage, job_lease, message, turn
from conftest import migrated_engine
from test_history import AUTH, TOKEN, client_for, send

pytestmark = pytest.mark.limits


@pytest.fixture
def store():
    engine = migrated_engine()
    clock = [int(datetime(2026, 12, 30, 12, tzinfo=timezone.utc).timestamp() * 1000)]
    history = HistoryStore(engine, TOKEN, clock=lambda: clock[0])
    history.test_clock = clock
    yield history
    engine.dispose()


def admit(store, owner="buyer-a", identifier=None, key=None):
    identifier = identifier or store.create(owner)["id"]
    value = store.begin_turn(owner, identifier, key or str(uuid4()), "Cỡ 42")
    return identifier, value


def complete(store, identifier, value, owner="buyer-a"):
    return store.complete_turn(owner, identifier, value["turn_id"], value["version"], "Đã nhận.")


def usage(store, owner="buyer-a", day=None):
    with store.engine.connect() as connection:
        return connection.execute(select(daily_usage).where(daily_usage.c.owner_id == owner,
            daily_usage.c.usage_day == (day or usage_day(store.test_clock[0])))).mappings().one()


def test_twentieth_message_then_429_with_retry_after_and_replay_at_quota(store):
    with client_for(store) as client:
        identifier = store.create("buyer-a")["id"]
        key = str(uuid4())
        first = send(client, identifier, "Cỡ 42", key=key)
        for remaining in range(18, -1, -1):
            response = send(client, identifier, "Cỡ 42")
            assert response.status_code == 200
            assert response.json()["data"]["remainingToday"] == remaining
        exhausted = send(client, store.create("buyer-a")["id"], "Cỡ 42")
        assert exhausted.status_code == 429
        assert int(exhausted.headers["Retry-After"]) == retry_after(store.test_clock[0])
        assert send(client, identifier, "Cỡ 42", key=key).json() == first.json()
        assert send(client, identifier, "Cỡ 41", key=key).status_code == 409
    assert usage(store)["accepted"] == 20


def test_delete_and_provider_failure_do_not_refund_slot(store):
    store.daily_limit = 2
    identifier, started = admit(store)
    store.fail_turn("buyer-a", identifier, started["turn_id"])
    store.remove("buyer-a", identifier)
    identifier, started = admit(store)
    complete(store, identifier, started)
    store.remove("buyer-a", identifier)
    assert usage(store)["accepted"] == 2
    with pytest.raises(HistoryError) as error:
        admit(store)
    assert error.value.status == 429


def test_day_is_vietnam_midnight_and_replay_does_not_consume_new_day(store):
    store.daily_limit = 1
    store.test_clock[0] = int(datetime(2026, 12, 30, 16, 59, 59, tzinfo=timezone.utc).timestamp() * 1000)
    key = str(uuid4())
    identifier, started = admit(store, key=key)
    result = complete(store, identifier, started)
    old_day = usage_day(store.test_clock[0])
    assert retry_after(store.test_clock[0]) == 1
    store.test_clock[0] += 1000
    assert usage_day(store.test_clock[0]) != old_day
    assert store.begin_turn("buyer-a", identifier, key, "Cỡ 42")["replay"] == result
    new_id, new_started = admit(store)
    complete(store, new_id, new_started)
    assert usage(store)["accepted"] == usage(store, day=old_day)["accepted"] == 1


def test_changed_limit_uses_existing_shared_counter(store):
    identifier, started = admit(store)
    complete(store, identifier, started)
    store.daily_limit = 1
    with pytest.raises(HistoryError) as error:
        admit(store)
    assert error.value.status == 429
    store.daily_limit = 3
    identifier, started = admit(store)
    assert complete(store, identifier, started)["remainingToday"] == 1


def test_failed_validation_and_rollback_do_not_take_slot(store, monkeypatch):
    identifier = store.create("buyer-a")["id"]
    import chatbot_service.history as history
    original = history.redact
    calls = [0]
    def fail_combined(value):
        calls[0] += 1
        if calls[0] >= 3:
            raise RuntimeError("fixture rollback")
        return original(value)
    monkeypatch.setattr(history, "redact", fail_combined)
    with pytest.raises(RuntimeError):
        store.begin_turn("buyer-a", identifier, str(uuid4()), "Cỡ 42")
    with store.engine.connect() as connection:
        for table in (daily_usage, message, turn):
            assert connection.scalar(select(func.count()).select_from(table)) == 0


def test_owner_check_before_quota_or_replay(store):
    key = str(uuid4())
    identifier, started = admit(store, key=key)
    complete(store, identifier, started)
    with pytest.raises(HistoryError) as error:
        store.begin_turn("buyer-b", identifier, key, "Cỡ 42")
    assert error.value.status == 404
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(daily_usage)) == 1


def test_expired_turn_cannot_complete_renew_or_replay_and_new_key_recovers(store):
    key = str(uuid4())
    identifier, started = admit(store, key=key)
    store.test_clock[0] += 60000
    for operation in (lambda: complete(store, identifier, started),
                      lambda: store.renew_turn("buyer-a", identifier, started["turn_id"], started["version"]),
                      lambda: store.begin_turn("buyer-a", identifier, key, "Cỡ 42")):
        with pytest.raises(HistoryError) as error:
            operation()
        assert error.value.status == 409
    new = store.begin_turn("buyer-a", identifier, str(uuid4()), "Cỡ 42")
    complete(store, identifier, new)
    assert usage(store)["accepted"] == 2
    with store.engine.connect() as connection:
        assert connection.scalar(select(turn.c.state).where(turn.c.id == started["turn_id"])) == "failed"
        assert connection.scalar(select(func.count()).select_from(message)) == 3


def test_renewed_turn_completes_with_same_version(store):
    identifier, started = admit(store)
    store.test_clock[0] += 59000
    store.renew_turn("buyer-a", identifier, started["turn_id"], started["version"])
    store.test_clock[0] += 59000
    assert complete(store, identifier, started)["remainingToday"] == 19


def test_completion_rechecks_lease_after_filtering_before_persisting(store, monkeypatch):
    import chatbot_service.history as history
    identifier, started = admit(store)
    original = history.redact
    def slow_filter(value):
        if '\n' in value:
            store.test_clock[0] += 60000
        return original(value)
    monkeypatch.setattr(history, 'redact', slow_filter)
    with pytest.raises(HistoryError) as error:
        complete(store, identifier, started)
    assert error.value.status == 409
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(message)) == 1
        assert connection.scalar(select(turn.c.state)) == 'running'


def test_token_reservation_and_settlement_are_idempotent(store):
    identifier, started = admit(store)
    args = ("buyer-a", identifier, started["turn_id"], started["version"])
    store.reserve_tokens(*args, 1000)
    store.reserve_tokens(*args, 1000)
    assert usage(store)["reserved_tokens"] == 1000
    store.settle_tokens(*args, 120, 30)
    store.settle_tokens(*args, 120, 30)
    result = usage(store)
    assert (result["reserved_tokens"], result["input_tokens"], result["output_tokens"]) == (0, 120, 30)
    complete(store, identifier, started)
    assert store.metrics.values["chatbot_usage_unknown_total"] == 0
    assert store.metrics.values["chatbot_input_tokens_total"] == 120


@pytest.mark.parametrize("amount", [0, -1, True, 1.5, MAX_TURN_TOKENS + 1])
def test_invalid_token_reservation_is_rejected(store, amount):
    identifier, started = admit(store)
    with pytest.raises(HistoryError) as error:
        store.reserve_tokens("buyer-a", identifier, started["turn_id"], started["version"], amount)
    assert error.value.status == 422
    assert usage(store)["reserved_tokens"] == 0


def test_token_conflicts_do_not_change_ledger(store):
    identifier, started = admit(store)
    args = ("buyer-a", identifier, started["turn_id"], started["version"])
    store.reserve_tokens(*args, 100)
    for action in (lambda: store.reserve_tokens(*args, 200), lambda: store.settle_tokens(*args, 101, 0)):
        with pytest.raises(HistoryError) as error:
            action()
        assert error.value.status == 409
    assert usage(store)["reserved_tokens"] == 100
    store.settle_tokens(*args, 20, 5)
    with pytest.raises(HistoryError):
        store.settle_tokens(*args, 30, 5)
    assert usage(store)["input_tokens"] == 20


def test_unknown_usage_is_retained_after_failure_deletion_and_recovery(store):
    identifier, started = admit(store)
    store.reserve_tokens("buyer-a", identifier, started["turn_id"], started["version"], 1000)
    store.test_clock[0] += 60000
    job = Maintenance(store)
    assert job.run_once()
    assert usage(store)["reserved_tokens"] == 1000
    assert store.metrics.values["chatbot_usage_unknown_total"] == 1
    store.fail_turn("buyer-a", identifier, started["turn_id"])
    store.remove("buyer-a", identifier)
    assert usage(store)["reserved_tokens"] == 1000
    assert store.metrics.values["chatbot_usage_unknown_total"] == 1


def test_deletion_before_settlement_keeps_reservation_and_counts_unknown_once(store):
    identifier, started = admit(store)
    store.reserve_tokens('buyer-a', identifier, started['turn_id'], started['version'], 1000)
    store.remove('buyer-a', identifier)
    assert usage(store)['reserved_tokens'] == 1000
    assert store.metrics.values['chatbot_usage_unknown_total'] == 1
    with pytest.raises(HistoryError) as error:
        store.settle_tokens('buyer-a', identifier, started['turn_id'], started['version'], 10, 10)
    assert error.value.status == 404
    assert usage(store)['reserved_tokens'] == 1000
def expired_conversation(store):
    identifier, started = admit(store)
    complete(store, identifier, started)
    with store.engine.begin() as connection:
        connection.execute(update(conversation).where(conversation.c.id == identifier)
                           .values(expires_at=store.test_clock[0]))
    return identifier


def test_cleanup_cascades_expired_only_and_keeps_today_quota(store):
    identifier = expired_conversation(store)
    live = store.create("buyer-a")["id"]
    job = Maintenance(store)
    assert job.run_once()
    assert not Maintenance(store).run_once()
    with store.engine.connect() as connection:
        assert list(connection.scalars(select(conversation.c.id))) == [live]
        for table in (message, turn):
            assert connection.scalar(select(func.count()).select_from(table)) == 0
    assert usage(store)["accepted"] == 1
    assert store.metrics.values["chatbot_cleanup_deleted_total"] == 1


def test_cleanup_rechecks_renewal_after_candidate_selection(store, monkeypatch):
    identifier = expired_conversation(store)
    job = Maintenance(store)
    original = job.candidates
    def renewed(connection, now):
        ids = original(connection, now)
        connection.execute(update(conversation).where(conversation.c.id == identifier)
                           .values(expires_at=now + THIRTY_DAYS_MS))
        return ids
    monkeypatch.setattr(job, "candidates", renewed)
    assert job.run_once()
    assert store.messages("buyer-a", identifier, 20)["items"]
    assert store.metrics.values["chatbot_cleanup_deleted_total"] == 0


def test_lease_loss_after_delete_rolls_back_batch_and_next_worker_resumes(store, monkeypatch):
    identifier = expired_conversation(store)
    job = Maintenance(store)
    holder = job.acquire()
    assert Maintenance(store).acquire() is None
    original = job.assert_lease
    calls = [0]
    def lose_after_delete(connection, token):
        calls[0] += 1
        if calls[0] == 3:
            store.test_clock[0] += 60000
        return original(connection, token)
    monkeypatch.setattr(job, "assert_lease", lose_after_delete)
    with pytest.raises(LeaseLost):
        job.cleanup_batch(holder)
    with store.engine.connect() as connection:
        assert connection.scalar(select(conversation.c.id)) == identifier
    assert store.metrics.values["chatbot_cleanup_deleted_total"] == 0
    next_job = Maintenance(store)
    next_holder = next_job.acquire()
    assert next_holder is not None and next_holder != holder
    with pytest.raises(LeaseLost):
        job.cleanup_batch(holder)
    next_job.cleanup_batch(next_holder)
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(conversation)) == 0


def test_cleanup_db_error_rolls_back_and_logs_only_event(store, monkeypatch, caplog):
    identifier = expired_conversation(store)
    job = Maintenance(store)
    original = job.assert_lease
    calls = [0]
    def fail_after_delete(connection, holder):
        calls[0] += 1
        # recover_batch uses assert twice, then cleanup uses three.
        if calls[0] == 5:
            raise OperationalError("fixture-private-sql", {}, Exception("fixture-private-content"))
        return original(connection, holder)
    monkeypatch.setattr(job, "assert_lease", fail_after_delete)
    with pytest.raises(OperationalError):
        job.run_once()
    with store.engine.connect() as connection:
        assert connection.scalar(select(conversation.c.id)) == identifier
    assert "fixture-private" not in caplog.text
    assert store.metrics.values["chatbot_cleanup_errors_total"] == 1


def test_job_acquisition_failure_is_observable_without_logging_sql(store, monkeypatch, caplog):
    job = Maintenance(store)
    def failed():
        raise OperationalError('fixture-private-sql', {}, Exception('fixture-private-content'))
    monkeypatch.setattr(job, 'acquire', failed)
    with pytest.raises(OperationalError):
        job.run_once()
    assert store.metrics.values['chatbot_cleanup_errors_total'] == 1
    assert 'fixture-private' not in caplog.text


def test_api_fails_closed_if_shared_usage_storage_is_unavailable(store, monkeypatch):
    import chatbot_service.history as history
    identifier = store.create('buyer-a')['id']
    def failed(*args):
        raise OperationalError('fixture-private-sql', {}, Exception('fixture-private-content'))
    monkeypatch.setattr(history, 'take_slot', failed)
    with client_for(store) as client:
        response = send(client, identifier, 'Cỡ 42')
    assert response.status_code == 503
    assert 'fixture-private' not in response.text
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(turn)) == 0
        assert connection.scalar(select(func.count()).select_from(message)) == 0


def test_scheduler_shutdown_waits_for_current_batch_and_stops_polling(store, monkeypatch):
    import asyncio
    from threading import Event
    job = Maintenance(store)
    started, release = Event(), Event()
    calls = []
    def work():
        calls.append(1)
        started.set()
        assert release.wait(timeout=3)
        return True
    monkeypatch.setattr(job, 'run_once', work)
    async def exercise():
        await job.start()
        assert await asyncio.to_thread(started.wait, 2)
        closing = asyncio.create_task(job.close())
        await asyncio.sleep(0.01)
        assert not closing.done()
        release.set()
        await closing
        await asyncio.sleep(0.01)
        assert len(calls) == 1
    asyncio.run(exercise())


def test_schema_failure_prevents_worker_start(store, monkeypatch):
    import httpx
    from fastapi.testclient import TestClient
    from chatbot_service.app import create_app
    from chatbot_service.discovery import EurekaClient
    events = []
    class Worker:
        async def start(self):
            events.append('start')
        async def close(self):
            events.append('close')
    def wrong_schema():
        raise ConfigurationError('migration unavailable')
    monkeypatch.setattr(store, 'ready', wrong_schema)
    config = Settings(TOKEN)
    registry = EurekaClient(config, transport=httpx.MockTransport(lambda r: httpx.Response(204)))
    app = create_app(config, discovery=registry, history=store, maintenance=Worker())
    with pytest.raises(ConfigurationError):
        with TestClient(app):
            pass
    assert events == ['close']


def test_worker_shutdown_failure_still_closes_discovery(store):
    from fastapi.testclient import TestClient
    from chatbot_service.app import create_app
    events = []
    class Registry:
        ready = True
        async def start(self):
            events.append('registry-start')
        async def close(self):
            events.append('registry-close')
    class Worker:
        async def start(self):
            events.append('worker-start')
        async def close(self):
            events.append('worker-close')
            raise RuntimeError('fixture shutdown failure')
    app = create_app(Settings(TOKEN), discovery=Registry(), history=store, maintenance=Worker())
    with pytest.raises(RuntimeError, match='fixture shutdown failure'):
        with TestClient(app):
            pass
    assert events == ['registry-start', 'worker-start', 'worker-close', 'registry-close']


def test_old_usage_cleanup_waits_for_running_turn_and_never_resets_today(store):
    identifier, started = admit(store)
    old_day = usage_day(store.test_clock[0])
    store.test_clock[0] += 24 * 3600000
    with store.engine.begin() as connection:
        connection.execute(update(turn).where(turn.c.id == started["turn_id"])
                           .values(lease_until=store.test_clock[0] + 60000))
    fresh_id, fresh = admit(store)
    job = Maintenance(store)
    assert job.run_once()
    assert usage(store, day=old_day)["accepted"] == 1
    complete(store, identifier, started)
    store.test_clock[0] += 3600000
    assert job.run_once()
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(daily_usage)) == 1
    assert usage(store)["accepted"] == 1


def test_metrics_have_fixed_names_and_no_chat_or_identity(store):
    identifier, started = admit(store, owner="owner-private-sentinel")
    complete(store, identifier, started, "owner-private-sentinel")
    with client_for(store) as client:
        response = client.get('/metrics')
    assert response.status_code == 200
    assert 'chatbot_accepted_total 1' in response.text
    assert 'owner-private-sentinel' not in response.text
    assert identifier not in response.text and TOKEN not in response.text
    assert 'Cỡ 42' not in response.text
    assert '{' not in response.text  # no dynamic labels


@pytest.mark.parametrize("name", ["CHATBOT_DAILY_MESSAGES", "CHATBOT_TURN_LEASE_SECONDS",
                                  "CHATBOT_CLEANUP_INTERVAL_SECONDS"])
@pytest.mark.parametrize("value", ["0", "-1", "1.5", "true", "", "99999999"])
def test_limits_configuration_rejects_invalid_values(monkeypatch, name, value):
    monkeypatch.setenv('SECURITY_GATEWAY_TOKEN', TOKEN)
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigurationError):
        Settings.from_env()


def test_migration_001_upgrade_preserves_history_and_backfills_quota():
    engine = migrated_engine('001')
    try:
        now = int(datetime(2026, 12, 30, 17, tzinfo=timezone.utc).timestamp() * 1000)
        identifier, turn_id = str(uuid4()), str(uuid4())
        with engine.begin() as connection:
            connection.execute(insert(conversation).values(id=identifier, owner_id='legacy-buyer', created_at=now,
                last_activity_at=now, expires_at=now + THIRTY_DAYS_MS, version=1))
            connection.execute(insert(turn).values(id=turn_id, conversation_id=identifier, request_key=str(uuid4()),
                input_digest='a' * 64, state='running', created_at=now))
            connection.execute(insert(message).values(id=str(uuid4()), conversation_id=identifier,
                turn_id=turn_id, seq=1, role='user', filtered_text='Cỡ 42', created_at=now))
        with pytest.raises(ConfigurationError):
            check_schema(engine)
        config = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
        for _ in range(2):
            with engine.begin() as connection:
                config.attributes['connection'] = connection
                command.upgrade(config, 'head')
        check_schema(engine)
        with engine.connect() as connection:
            assert connection.scalar(select(message.c.filtered_text)) == 'Cỡ 42'
            row = connection.execute(select(daily_usage)).mappings().one()
            assert row['accepted'] == 1 and row['usage_day'] == usage_day(now)
            assert connection.scalar(select(turn.c.lease_until)) == now + 60000
    finally:
        engine.dispose()
