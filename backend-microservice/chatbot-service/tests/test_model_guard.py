"""U04 guard integration with the migrated in-memory U03 store, no model network."""

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from chatbot_service.history import HistoryStore, HistoryError
from chatbot_service.llm.core import Core, Limits, SAFE_FAILURE
from chatbot_service.llm.fake import FakeModel
from chatbot_service.llm.guard import HistoryGuard
from chatbot_service.llm.types import Message, ModelReply, ProviderError, Text, Usage
from chatbot_service.tables import daily_usage, message, turn
from conftest import migrated_engine
from test_adapters import QUESTION, Guard, call, final, tool

pytestmark = pytest.mark.adapters


@pytest.fixture
def admitted():
    engine = migrated_engine()
    clock = [1800000000000]
    store = HistoryStore(engine, 'u04-fixture-gateway-not-real', clock=lambda: clock[0])
    identifier, key = store.create('buyer-a')['id'], str(uuid4())
    started = store.begin_turn('buyer-a', identifier, key, 'Cỡ 42')
    guard = HistoryGuard(store, owner='buyer-a', conversation_id=identifier,
                         turn_id=started['turn_id'], version=started['version'])
    yield store, clock, identifier, key, started, guard
    engine.dispose()


def ledger(store):
    with store.engine.connect() as connection:
        return connection.execute(select(daily_usage)).mappings().one()


def test_known_usage_settles_u03_once_and_core_does_not_open_post_or_write_reply(admitted):
    store, clock, identifier, key, started, guard = admitted
    result = asyncio.run(Core(FakeModel([final()])).run(QUESTION, guard=guard))
    assert result.outcome == 'final'
    usage = ledger(store)
    assert (usage['accepted'], usage['reserved_tokens'], usage['input_tokens'], usage['output_tokens']) == (1, 0, 10, 3)
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(message)) == 1
    # U05 owns API/result persistence; simulate that final step explicitly in this fixture.
    stored = store.complete_turn('buyer-a', identifier, started['turn_id'], started['version'], result.text)
    assert store.begin_turn('buyer-a', identifier, key, 'Cỡ 42')['replay'] == stored
    assert ledger(store)['accepted'] == 1


def test_unknown_usage_retains_full_reservation_and_is_not_free(admitted):
    store, clock, identifier, key, started, guard = admitted
    result = asyncio.run(Core(FakeModel([final(usage=Usage())])).run(QUESTION, guard=guard))
    assert result.outcome == 'final' and not result.usage.known
    assert ledger(store)['reserved_tokens'] == 52224
    store.complete_turn('buyer-a', identifier, started['turn_id'], started['version'], result.text)
    assert ledger(store)['reserved_tokens'] == 52224
    assert store.metrics.values['chatbot_usage_unknown_total'] == 1


def test_wrong_owner_cannot_reserve_or_reach_model(admitted):
    store, clock, identifier, key, started, guard = admitted
    model = FakeModel([final()])
    other = HistoryGuard(store, owner='buyer-b', conversation_id=identifier,
                         turn_id=started['turn_id'], version=started['version'])
    with pytest.raises(HistoryError) as raised:
        asyncio.run(Core(model).run(QUESTION, guard=other))
    assert raised.value.status == 404 and model.requests == []
    assert ledger(store)['reserved_tokens'] == 0


def test_delete_while_model_pending_blocks_answer_and_keeps_reserved_usage(admitted):
    store, clock, identifier, key, started, guard = admitted
    def removed(request):
        store.remove('buyer-a', identifier)
        return final('Đến muộn.')
    model = FakeModel([removed])
    with pytest.raises(HistoryError) as raised:
        asyncio.run(Core(model).run(QUESTION, guard=guard))
    assert raised.value.status == 404 and len(model.requests) == 1
    assert ledger(store)['reserved_tokens'] == 52224
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(message)) == 0
        assert connection.scalar(select(func.count()).select_from(turn)) == 0


def test_lost_lease_during_model_call_cannot_emit_or_settle(admitted):
    store, clock, identifier, key, started, guard = admitted
    def lease_lost(request):
        clock[0] += 60000
        return final()
    with pytest.raises(HistoryError) as raised:
        asyncio.run(Core(FakeModel([lease_lost])).run(QUESTION, guard=guard))
    assert raised.value.status == 409
    assert ledger(store)['reserved_tokens'] == 52224
    with store.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(message)) == 1


@pytest.mark.parametrize('code', ['network','timeout','rate_limited','auth'])
def test_provider_failure_marks_failed_and_retains_slot_without_replay(admitted, code):
    store, clock, identifier, key, started, guard = admitted
    model = FakeModel([ProviderError(code)])
    result = asyncio.run(Core(model).run(QUESTION, guard=guard))
    assert result.outcome == code and result.text == SAFE_FAILURE
    assert len(model.requests) == 1 and ledger(store)['accepted'] == 1
    assert ledger(store)['reserved_tokens'] == 52224
    with store.engine.connect() as connection:
        assert connection.scalar(select(turn.c.state)) == 'failed'
        assert connection.scalar(select(func.count()).select_from(message)) == 1
    with pytest.raises(HistoryError) as raised:
        store.begin_turn('buyer-a', identifier, key, 'Cỡ 42')
    assert raised.value.status == 409 and ledger(store)['accepted'] == 1


def test_cancellation_marks_turn_failed_and_does_not_publish_draft(admitted):
    store, clock, identifier, key, started, guard = admitted
    async def cancelled(request):
        raise asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(Core(FakeModel([cancelled])).run(QUESTION, guard=guard))
    with store.engine.connect() as connection:
        assert connection.scalar(select(turn.c.state)) == 'failed'
        assert connection.scalar(select(func.count()).select_from(message)) == 1
    assert ledger(store)['accepted'] == 1 and ledger(store)['reserved_tokens'] == 52224


def test_context_budget_drops_oldest_complete_pair_and_preserves_latest_question():
    context = (Message('user', (Text('A' * 4000),)), Message('assistant', (Text('B' * 4000),)),
        Message('user', (Text('Mây đen cỡ 42.'),)), Message('assistant', (Text('Đã nhận.'),)),
        Message('user', (Text('Đôi đó có màu trắng cỡ 41 không?'),)))
    model = FakeModel([final()])
    assert asyncio.run(Core(model).run(context, guard=Guard())).outcome == 'final'
    assert model.requests[0].messages == context[2:]


def test_does_not_cut_active_tool_chain_to_fit_budget():
    calls = []
    model = FakeModel([call(), final()])
    registered = tool(calls, result={'data':'X' * 10000})
    result = asyncio.run(Core(model, tools=(registered,)).run(QUESTION, guard=Guard()))
    assert result.outcome == 'bad_request' and len(model.requests) == 1 and len(calls) == 1


def test_total_deadline_does_not_restart_after_response():
    clock = [0]
    def delayed(request):
        clock[0] += 31
        return final()
    result = asyncio.run(Core(FakeModel([delayed]), clock=lambda: clock[0]).run(QUESTION, guard=Guard()))
    assert result.outcome == 'timeout' and result.requests == 1 and result.text == SAFE_FAILURE


def test_per_request_timeout_cancels_work_without_retry():
    was_cancelled = []
    async def delayed(request):
        try:
            await asyncio.sleep(10)
        finally:
            was_cancelled.append(True)
    model = FakeModel([delayed])
    result = asyncio.run(Core(model, limits=Limits(seconds=0.02)).run(QUESTION, guard=Guard()))
    assert result.outcome == 'timeout' and len(model.requests) == 1 and was_cancelled == [True]


def test_u03_public_endpoint_still_does_not_call_model(admitted, monkeypatch):
    from test_history import client_for, send
    store, clock, identifier, key, started, guard = admitted
    store.fail_turn('buyer-a', identifier, started['turn_id'])
    def forbidden(*args, **kwargs):
        raise AssertionError('U04 must not activate the public model path')
    monkeypatch.setattr(Core, 'run', forbidden)
    with client_for(store) as client:
        response = send(client, identifier, 'Cỡ 42')
    assert response.status_code == 200
    assert response.json()['data']['outcome'] == 'unavailable'
