"""Scenarios against the dedicated disposable ecommerce_chatbot test database."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from sqlalchemy import inspect, select, text

from chatbot_service.database import open_database, check_schema
from chatbot_service.history import HistoryStore, HistoryError, THIRTY_DAYS_MS
from chatbot_service.tables import conversation, message, turn


def run_mysql_scenarios(token):
    engine = open_database()
    try:
        check_schema(engine)
        assert set(inspect(engine).get_table_names()) == {
            "alembic_version", "conversation", "turn", "message", "daily_usage", "job_lease"}
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT DATABASE()")) == "ecommerce_chatbot"
        clock = [1800000000000]
        store = HistoryStore(engine, token, clock=lambda: clock[0])
        owner = "mysql-" + str(uuid4())
        identifier = store.create(owner)["id"]
        try:
            store.messages(owner.upper(), identifier, 20)
            raise AssertionError("MySQL owner comparison must be case sensitive")
        except HistoryError as error:
            assert error.status == 404
        started = store.begin_turn(owner, identifier, str(uuid4()), "Cỡ 42. SĐT mình là 0901234567.")
        assert "0901234567" not in str(started)
        store.complete_turn(owner, identifier, started["turn_id"], started["version"], "Đã nhận.")
        assert len(store.messages(owner, identifier, 20)["items"]) == 2
        print("PASS MySQL migration 001, utf8mb4, owner isolation and filtered persistence")

        concurrent = store.create(owner)["id"]
        keys = [str(uuid4()), str(uuid4())]
        def append(index):
            try:
                return store.begin_turn(owner, concurrent, keys[index], "Cỡ 42")
            except HistoryError as error:
                return error.status
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(append, range(2)))
        assert sum(isinstance(result, dict) for result in results) == 1
        assert results.count(409) == 1
        winner = next(result for result in results if isinstance(result, dict))
        # A different connection deletes while the response is outside the transaction.
        other_engine = open_database()
        try:
            HistoryStore(other_engine, token, clock=lambda: clock[0]).remove(owner, concurrent)
        finally:
            other_engine.dispose()
        try:
            store.complete_turn(owner, concurrent, winner["turn_id"], winner["version"], "Đến muộn.")
            raise AssertionError("Completion recreated a deleted conversation")
        except HistoryError as error:
            assert error.status == 404
        with engine.connect() as connection:
            assert connection.scalar(select(turn.c.id).where(turn.c.conversation_id == concurrent)) is None
            assert connection.scalar(select(message.c.id).where(message.c.conversation_id == concurrent)) is None
        print("PASS MySQL concurrent writers, row locking, cascade and delete-before-completion")

        original = clock[0]
        clock[0] += THIRTY_DAYS_MS
        try:
            store.messages(owner, identifier, 20)
            raise AssertionError("Expired history was readable")
        except HistoryError as error:
            assert error.status == 404
        clock[0] = original
        store.remove(owner, identifier)
        print("PASS MySQL exact 30-day expiry without a cleanup job")
    finally:
        engine.dispose()
