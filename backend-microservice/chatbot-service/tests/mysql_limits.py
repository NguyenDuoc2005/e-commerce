"""U03 concurrency on a dedicated MySQL test DB, never on the marketplace stack."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import func, insert, select, text, update

from chatbot_service.database import open_database, check_schema
from chatbot_service.history import HistoryError, HistoryStore, THIRTY_DAYS_MS
from chatbot_service.limits import usage_day
from chatbot_service.maintenance import LeaseLost, Maintenance
from chatbot_service.tables import conversation, daily_usage, job_lease, message, turn


def run_mysql_limits():
    first, second = open_database(), open_database()
    clock = [1800000000000]
    try:
        check_schema(first)
        stores = [HistoryStore(engine, "u03-mysql-fixture-token", clock=lambda: clock[0])
                  for engine in (first, second)]
        owner = "u03-mysql-" + str(uuid4())
        identifiers = [store.create(owner)["id"] for store in stores]
        with first.begin() as connection:
            connection.execute(insert(daily_usage).values(owner_id=owner, usage_day=usage_day(clock[0]), accepted=19))
        gate = Barrier(2)
        keys = [str(uuid4()), str(uuid4())]
        def compete(index):
            gate.wait(timeout=10)
            try:
                result = stores[index].begin_turn(owner, identifiers[index], keys[index], "Cỡ 42")
                return index, result
            except HistoryError as error:
                return index, error.status
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(compete, range(2)))
        assert sum(isinstance(result, dict) for _, result in results) == 1
        assert [result for _, result in results if isinstance(result, int)] == [429]
        winner, active = next((index, result) for index, result in results if isinstance(result, dict))
        chosen = stores[winner]
        args = (owner, identifiers[winner], active["turn_id"], active["version"])
        chosen.reserve_tokens(*args, 1000)
        # The other process retries the same reservation/settlement independently.
        stores[1 - winner].reserve_tokens(*args, 1000)
        chosen.settle_tokens(*args, 120, 30)
        stores[1 - winner].settle_tokens(*args, 120, 30)
        completed = chosen.complete_turn(*args, "Đã nhận.")
        replay = stores[1 - winner].begin_turn(owner, identifiers[winner], keys[winner], "Cỡ 42")
        assert replay["replay"] == completed and completed["remainingToday"] == 0
        with first.connect() as connection:
            row = connection.execute(select(daily_usage).where(daily_usage.c.owner_id == owner)).mappings().one()
            assert (row["accepted"], row["reserved_tokens"], row["input_tokens"], row["output_tokens"]) == (20, 0, 120, 30)
        print("PASS MySQL two workers compete for slot 20; replay/token settlement not double-counted")

        # A single UUID retried concurrently also admits exactly once.
        same_owner = "u03-same-key-" + str(uuid4())
        same_id, same_key = stores[0].create(same_owner)["id"], str(uuid4())
        gate = Barrier(2)
        def same_request(index):
            gate.wait(timeout=10)
            try:
                return stores[index].begin_turn(same_owner, same_id, same_key, "Cỡ 42")
            except HistoryError as error:
                return error.status
        with ThreadPoolExecutor(max_workers=2) as workers:
            same = list(workers.map(same_request, range(2)))
        assert sum(isinstance(result, dict) for result in same) == 1 and same.count(409) == 1
        with first.connect() as connection:
            assert connection.scalar(select(daily_usage.c.accepted).where(daily_usage.c.owner_id == same_owner)) == 1

        jobs = [Maintenance(store) for store in stores]
        gate = Barrier(2)
        def acquire(index):
            gate.wait(timeout=10)
            return jobs[index].acquire()
        with ThreadPoolExecutor(max_workers=2) as workers:
            holders = list(workers.map(acquire, range(2)))
        assert sum(holder is not None for holder in holders) == 1
        winner = next(index for index, holder in enumerate(holders) if holder)
        holder = holders[winner]
        clock[0] += 60000
        replacement = jobs[1 - winner].acquire()
        assert replacement and replacement != holder
        try:
            jobs[winner].cleanup_batch(holder)
            raise AssertionError("Old worker retained lease")
        except LeaseLost:
            pass
        recovered = jobs[1 - winner].recover_batch(replacement)
        assert recovered >= 1
        old = next(result for result in same if isinstance(result, dict))
        try:
            stores[0].complete_turn(same_owner, same_id, old["turn_id"], old["version"], "Đến muộn.")
            raise AssertionError("Late completion survived lease loss")
        except HistoryError as error:
            assert error.status == 409
        print("PASS MySQL single maintenance holder, fenced takeover, crash recovery and late reply rejection")

        # The application renewed this history before the cleanup lock was acquired.
        expired = stores[0].create("u03-expired")["id"]
        renewed = stores[0].create("u03-renewed")["id"]
        with first.begin() as connection:
            connection.execute(update(conversation).where(conversation.c.id.in_([expired, renewed]))
                               .values(expires_at=clock[0]))
        with second.begin() as connection:
            connection.execute(update(conversation).where(conversation.c.id == renewed)
                               .values(expires_at=clock[0] + THIRTY_DAYS_MS))
        jobs[1 - winner].cleanup_batch(replacement)
        with first.connect() as connection:
            assert connection.scalar(select(conversation.c.id).where(conversation.c.id == expired)) is None
            assert connection.scalar(select(conversation.c.id).where(conversation.c.id == renewed)) == renewed

        # Roll back an actual MySQL DELETE when the lease expires before commit.
        doomed = stores[0].create("u03-rollback")["id"]
        with first.begin() as connection:
            connection.execute(update(conversation).where(conversation.c.id == doomed).values(expires_at=clock[0]))
        rollback_job = jobs[1 - winner]
        original = rollback_job.assert_lease
        calls = [0]
        def lose(connection, token):
            calls[0] += 1
            if calls[0] == 3:
                clock[0] += 60000
            return original(connection, token)
        rollback_job.assert_lease = lose
        try:
            rollback_job.cleanup_batch(replacement)
            raise AssertionError("Cleanup committed after lease expiry")
        except LeaseLost:
            pass
        finally:
            rollback_job.assert_lease = original
        with first.connect() as connection:
            assert connection.scalar(select(conversation.c.id).where(conversation.c.id == doomed)) == doomed
        print("PASS MySQL renewal-before-cleanup, expiry delete and rollback after lease loss")

        # A turn admitted before midnight can still be running after midnight.
        # Keep its old-day ledger until it has been settled/finished.
        clock[0] -= 24 * 3600000
        overnight_owner = "u03-overnight-" + str(uuid4())
        overnight_id = stores[0].create(overnight_owner)["id"]
        overnight = stores[0].begin_turn(overnight_owner, overnight_id, str(uuid4()), "Cỡ 42")
        previous_day = usage_day(clock[0])
        clock[0] += 24 * 3600000
        with first.begin() as connection:
            connection.execute(update(turn).where(turn.c.id == overnight["turn_id"])
                               .values(lease_until=clock[0] + 60000))
        today_owner = "u03-today-" + str(uuid4())
        today_id = stores[0].create(today_owner)["id"]
        today = stores[0].begin_turn(today_owner, today_id, str(uuid4()), "Cỡ 42")
        stores[0].complete_turn(today_owner, today_id, today["turn_id"], today["version"], "Đã nhận.")
        assert jobs[0].run_once()
        with first.connect() as connection:
            assert connection.scalar(select(daily_usage.c.accepted).where(
                daily_usage.c.owner_id == overnight_owner, daily_usage.c.usage_day == previous_day)) == 1
        stores[0].complete_turn(overnight_owner, overnight_id, overnight["turn_id"], overnight["version"], "Đã nhận.")
        clock[0] += 3600000
        assert jobs[0].run_once()
        with first.connect() as connection:
            assert connection.scalar(select(daily_usage.c.accepted).where(
                daily_usage.c.owner_id == overnight_owner, daily_usage.c.usage_day == previous_day)) is None
            assert connection.scalar(select(daily_usage.c.accepted).where(daily_usage.c.owner_id == today_owner)) == 1
        print("PASS MySQL old-day quota cleanup waits for a running turn and preserves today's usage")

        # Exercise the actual DB clock rather than the deterministic test clock.
        production = HistoryStore(first, "u03-mysql-clock-fixture")
        with first.connect() as connection:
            db_now = production.now(connection)
            epoch = int(connection.scalar(text("SELECT UNIX_TIMESTAMP(CURRENT_TIMESTAMP(3)) * 1000")))
            assert abs(db_now - epoch) < 1000
        print("PASS MySQL clock for quota and lease decisions")
    finally:
        first.dispose()
        second.dispose()
