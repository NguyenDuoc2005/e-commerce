"""Bounded, leased cleanup. Every write rechecks expiry and the lease fencing token."""

import asyncio
import logging
from uuid import uuid4

from sqlalchemy import delete, exists, func, select, update
from starlette.concurrency import run_in_threadpool

from .limits import insert_once, usage_day
from .tables import conversation, daily_usage, job_lease, turn

logger = logging.getLogger("chatbot.maintenance")
JOB = "history-cleanup"


class LeaseLost(Exception):
    pass


class Maintenance:
    def __init__(self, store, *, interval_seconds=3600, lease_ms=60000, batch_size=100):
        if (type(interval_seconds) is not int or interval_seconds < 1 or type(lease_ms) is not int
                or lease_ms < 1 or type(batch_size) is not int or not 1 <= batch_size <= 100):
            raise ValueError("Invalid maintenance limits")
        self.store, self.engine, self.metrics = store, store.engine, store.metrics
        self.interval_ms, self.lease_ms, self.batch_size = interval_seconds * 1000, lease_ms, batch_size
        self.stopping = asyncio.Event()
        self.task = None

    def acquire(self):
        holder = str(uuid4())
        with self.engine.begin() as connection:
            insert_once(connection, job_lease, {"name": JOB, "holder": "", "lease_until": 0}, "name")
            now = self.store.now(connection)
            changed = connection.execute(update(job_lease).where(job_lease.c.name == JOB,
                job_lease.c.lease_until <= now).values(holder=holder, lease_until=now + self.lease_ms))
            return holder if changed.rowcount == 1 else None

    def assert_lease(self, connection, holder):
        row = connection.execute(select(job_lease).where(job_lease.c.name == JOB)
                                 .with_for_update()).mappings().one()
        now = self.store.now(connection)
        if row["holder"] != holder or row["lease_until"] <= now:
            raise LeaseLost()
        return now

    def candidates(self, connection, now):
        return list(connection.scalars(select(conversation.c.id)
            .where(conversation.c.expires_at <= now).order_by(conversation.c.expires_at, conversation.c.id)
            .limit(self.batch_size).with_for_update(skip_locked=True)))

    def cleanup_batch(self, holder):
        with self.engine.begin() as connection:
            now = self.assert_lease(connection, holder)
            ids = self.candidates(connection, now)
            now = self.assert_lease(connection, holder)
            unknown = connection.scalar(select(func.count()).select_from(turn.join(conversation)).where(
                conversation.c.id.in_(ids), conversation.c.expires_at <= now,
                turn.c.reserved_tokens > 0, turn.c.usage_known.is_(None))) if ids else 0
            deleted = connection.execute(delete(conversation).where(conversation.c.id.in_(ids),
                conversation.c.expires_at <= now)).rowcount if ids else 0
            now = self.assert_lease(connection, holder)
            connection.execute(update(job_lease).where(job_lease.c.name == JOB,
                job_lease.c.holder == holder).values(lease_until=now + self.lease_ms))
        self.metrics.add("chatbot_cleanup_deleted_total", deleted)
        self.metrics.add("chatbot_usage_unknown_total", unknown)
        return len(ids)

    def recover_batch(self, holder):
        with self.engine.begin() as connection:
            now = self.assert_lease(connection, holder)
            stale = exists(select(turn.c.id).where(turn.c.conversation_id == conversation.c.id,
                turn.c.state == "running", turn.c.lease_until <= now))
            ids = list(connection.scalars(select(conversation.c.id).where(stale)
                .order_by(conversation.c.id).limit(self.batch_size).with_for_update(skip_locked=True)))
            recovered = unknown = 0
            for identifier in ids:
                count, missing = self.store.expire_turns(connection, identifier, self.store.now(connection))
                recovered += count
                unknown += missing
            now = self.assert_lease(connection, holder)
            connection.execute(update(job_lease).where(job_lease.c.name == JOB,
                job_lease.c.holder == holder).values(lease_until=now + self.lease_ms))
        self.metrics.add("chatbot_turns_recovered_total", recovered)
        self.metrics.add("chatbot_usage_unknown_total", unknown)
        return len(ids)

    def finish(self, holder):
        with self.engine.begin() as connection:
            now = self.assert_lease(connection, holder)
            # Usage is deliberately independent of conversation deletion. Yesterday
            # remains until no running turn of that buyer/day needs settlement.
            pending = exists(select(turn.c.id).select_from(turn.join(conversation)).where(
                conversation.c.owner_id == daily_usage.c.owner_id,
                turn.c.usage_day == daily_usage.c.usage_day, turn.c.state == "running"))
            old_days = list(connection.execute(select(daily_usage.c.owner_id, daily_usage.c.usage_day)
                .where(daily_usage.c.usage_day < usage_day(now), ~pending)
                .limit(self.batch_size).with_for_update(skip_locked=True)))
            for owner, day in old_days:
                connection.execute(delete(daily_usage).where(daily_usage.c.owner_id == owner,
                    daily_usage.c.usage_day == day))
            backlog = connection.scalar(select(func.count()).select_from(conversation)
                                         .where(conversation.c.expires_at <= now))
            now = self.assert_lease(connection, holder)
            connection.execute(update(job_lease).where(job_lease.c.name == JOB,
                job_lease.c.holder == holder).values(holder="", lease_until=now + self.interval_ms))
        self.metrics.set("chatbot_expired_backlog", backlog)
        self.metrics.set("chatbot_cleanup_last_success_timestamp_seconds", now / 1000)

    def run_once(self):
        try:
            holder = self.acquire()
            if holder is None:
                return False
            # Bound the work in a pass; a backlog remains visible for the next pass.
            for operation in (self.recover_batch, self.cleanup_batch):
                for _ in range(100):
                    if self.stopping.is_set():
                        raise LeaseLost()
                    if operation(holder) < self.batch_size:
                        break
            self.finish(holder)
            return True
        except Exception:
            self.metrics.add("chatbot_cleanup_errors_total")
            logger.warning("event=cleanup_failed")
            # Keep the fencing row until expiry; another worker can then take over.
            raise

    async def start(self):
        async def loop():
            while not self.stopping.is_set():
                try:
                    await run_in_threadpool(self.run_once)
                except Exception:
                    # Error output is an event only, never SQL, chat or credentials.
                    pass
                try:
                    await asyncio.wait_for(self.stopping.wait(), timeout=30)
                except asyncio.TimeoutError:
                    pass
        self.task = asyncio.create_task(loop())

    async def close(self):
        self.stopping.set()
        if self.task is not None:
            await self.task
