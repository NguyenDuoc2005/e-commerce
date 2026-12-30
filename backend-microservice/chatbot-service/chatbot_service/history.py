"""Owner-scoped history with short transactions and optimistic turn completion."""

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import time
from uuid import uuid4

from sqlalchemy import and_, delete, func, insert, or_, select, text as sql_text, update

from .database import check_schema
from .privacy import redact
from .tables import conversation, message, turn, daily_usage
from .metrics import Metrics
from .limits import MAX_TURN_TOKENS, take_slot, usage_day, retry_after

THIRTY_DAYS_MS = 30 * 24 * 60 * 60 * 1000


class HistoryError(Exception):
    def __init__(self, status, code, *, retry_after=None):
        self.status, self.code = status, code
        self.retry_after = retry_after


def iso(value):
    return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def metadata(row):
    return {"id": row["id"], "createdAt": iso(row["created_at"]),
            "lastActivityAt": iso(row["last_activity_at"]), "expiresAt": iso(row["expires_at"])}


def public_message(row):
    return {"id": row["id"], "role": row["role"], "text": redact(row["filtered_text"]),
            "createdAt": iso(row["created_at"])}


class HistoryStore:
    def __init__(self, engine, gateway_token, *, clock=None, daily_limit=20, turn_lease_ms=60000,
                 metrics=None):
        if type(daily_limit) is not int or daily_limit <= 0 or type(turn_lease_ms) is not int or turn_lease_ms <= 0:
            raise ValueError("Limits must be positive integers")
        self.engine = engine
        self.clock = clock or (lambda: int(time.time() * 1000))
        self.database_clock = clock is None and engine.dialect.name == "mysql"
        self.daily_limit, self.turn_lease_ms = daily_limit, turn_lease_ms
        self.metrics = metrics or Metrics()
        self.cursor_key = hmac.digest(gateway_token.encode(), b"chatbot-history-cursor-v1", "sha256")

    def now(self, connection):
        if self.database_clock:
            return int(connection.scalar(sql_text("SELECT UNIX_TIMESTAMP(CURRENT_TIMESTAMP(3)) * 1000")))
        return self.clock()

    def ready(self):
        check_schema(self.engine)
        return True

    def quota(self, owner):
        # Read-only: checking quota never creates a row, consumes a slot or extends history.
        with self.engine.connect() as connection:
            now = self.now(connection)
            accepted = connection.scalar(select(daily_usage.c.accepted).where(
                daily_usage.c.owner_id == owner, daily_usage.c.usage_day == usage_day(now))) or 0
            return {"remainingToday": max(0, self.daily_limit - accepted), "limit": self.daily_limit,
                    "retryAfterSeconds": retry_after(now)}

    def scope(self, connection, owner, identifier, *, lock=False):
        query = select(conversation).where(conversation.c.id == identifier,
            conversation.c.owner_id == owner, conversation.c.expires_at > self.now(connection))
        if lock:
            query = query.with_for_update()
        row = connection.execute(query).mappings().first()
        if row is None or row["expires_at"] <= self.now(connection):
            raise HistoryError(404, "CONVERSATION_NOT_FOUND")
        return row

    def owner_tag(self, owner):
        return hmac.new(self.cursor_key, owner.encode(), hashlib.sha256).hexdigest()

    def encode_cursor(self, owner, kind, identifier, position):
        raw = json.dumps([1, self.owner_tag(owner), kind, identifier, position], separators=(",", ":")).encode()
        signature = hmac.digest(self.cursor_key, raw, "sha256")
        return base64.urlsafe_b64encode(raw + signature).decode().rstrip("=")

    def decode_cursor(self, cursor, owner, kind, identifier):
        if cursor is None:
            return None
        try:
            if len(cursor) > 2048:
                raise ValueError
            raw = base64.b64decode(cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True)
            payload, signature = raw[:-32], raw[-32:]
            if not hmac.compare_digest(signature, hmac.digest(self.cursor_key, payload, "sha256")):
                raise ValueError
            data = json.loads(payload)
            if not isinstance(data, list) or len(data) != 5 or data[0] != 1:
                raise ValueError
            if data[1:4] != [self.owner_tag(owner), kind, identifier]:
                raise HistoryError(404, "CONVERSATION_NOT_FOUND")
            position = data[4]
            if kind == "conversations":
                if (not isinstance(position, list) or len(position) != 2 or type(position[0]) is not int
                        or not isinstance(position[1], str) or len(position[1]) != 36):
                    raise ValueError
            elif type(position) is not int or position < 1:
                raise ValueError
            return position
        except (ValueError, TypeError, UnicodeError, IndexError):
            raise HistoryError(422, "INVALID_CURSOR") from None

    def create(self, owner):
        with self.engine.begin() as connection:
            now = self.now(connection)
            row = {"id": str(uuid4()), "owner_id": owner, "created_at": now,
                   "last_activity_at": now, "expires_at": now + THIRTY_DAYS_MS, "version": 0}
            connection.execute(insert(conversation).values(**row))
        return metadata(row)

    def conversations(self, owner, limit, cursor=None):
        before = self.decode_cursor(cursor, owner, "conversations", None)
        query = select(conversation).where(conversation.c.owner_id == owner)
        if before:
            query = query.where(or_(conversation.c.last_activity_at < before[0],
                and_(conversation.c.last_activity_at == before[0], conversation.c.id < before[1])))
        query = query.order_by(conversation.c.last_activity_at.desc(), conversation.c.id.desc()).limit(limit + 1)
        with self.engine.connect() as connection:
            query = query.where(conversation.c.expires_at > self.now(connection))
            rows = list(connection.execute(query).mappings())
        selected = rows[:limit]
        next_cursor = None
        if len(rows) > limit:
            row = selected[-1]
            next_cursor = self.encode_cursor(owner, "conversations", None, [row["last_activity_at"], row["id"]])
        return {"items": [metadata(row) for row in selected], "nextCursor": next_cursor}

    def messages(self, owner, identifier, limit, cursor=None):
        with self.engine.begin() as connection:
            self.scope(connection, owner, identifier, lock=True)
            before = self.decode_cursor(cursor, owner, "messages", identifier)
            query = select(message).where(message.c.conversation_id == identifier)
            if before:
                query = query.where(message.c.seq < before)
            rows = list(connection.execute(query.order_by(message.c.seq.desc()).limit(limit + 1)).mappings())
            selected = rows[:limit]
            next_cursor = self.encode_cursor(owner, "messages", identifier, selected[-1]["seq"]) if len(rows) > limit else None
            return {"items": [public_message(row) for row in reversed(selected)], "nextCursor": next_cursor}

    def remove(self, owner, identifier):
        with self.engine.begin() as connection:
            self.scope(connection, owner, identifier, lock=True)
            unknown = connection.scalar(select(func.count()).select_from(turn).where(
                turn.c.conversation_id == identifier, turn.c.reserved_tokens > 0,
                turn.c.usage_known.is_(None)))
            connection.execute(delete(conversation).where(conversation.c.id == identifier,
                                                         conversation.c.owner_id == owner))
        self.metrics.add("chatbot_usage_unknown_total", unknown)

    def begin_turn(self, owner, identifier, request_key, text):
        filtered = redact(text)
        digest = hashlib.sha256(filtered.encode()).hexdigest()
        with self.engine.begin() as connection:
            row = self.scope(connection, owner, identifier, lock=True)
            now = self.now(connection)
            existing = connection.execute(select(turn).where(turn.c.conversation_id == identifier,
                turn.c.request_key == request_key)).mappings().first()
            if existing:
                if existing["input_digest"] != digest or existing["state"] != "complete":
                    raise HistoryError(409, "TURN_CONFLICT")
                reply = connection.execute(select(message).where(message.c.turn_id == existing["id"],
                    message.c.role == "assistant")).mappings().one()
                return {"replay": {"turnId": existing["id"], "message": public_message(reply),
                                  "outcome": existing["outcome"], "remainingToday": existing["remaining_today"]}}
            # Recover a crashed writer only after locking this conversation. A late
            # completion is fenced by state, lease and conversation version.
            recovered, unknown = self.expire_turns(connection, identifier, now)
            running = connection.scalar(select(turn.c.id).where(turn.c.conversation_id == identifier,
                                                               turn.c.state == "running").limit(1))
            if running:
                raise HistoryError(409, "TURN_CONFLICT")
            day, remaining = take_slot(connection, owner, now, self.daily_limit)
            turn_id = str(uuid4())
            version = row["version"] + 1
            seq = (connection.scalar(select(func.max(message.c.seq)).where(message.c.conversation_id == identifier)) or 0) + 1
            connection.execute(insert(turn).values(id=turn_id, conversation_id=identifier,
                request_key=request_key, input_digest=digest, state="running", created_at=now,
                lease_until=now + self.turn_lease_ms, usage_day=day, remaining_today=remaining))
            connection.execute(insert(message).values(id=str(uuid4()), conversation_id=identifier,
                turn_id=turn_id, seq=seq, role="user", filtered_text=filtered, created_at=now))
            connection.execute(update(conversation).where(conversation.c.id == identifier).values(
                version=version, last_activity_at=now, expires_at=now + THIRTY_DAYS_MS))
            rows = connection.execute(select(message).where(message.c.conversation_id == identifier)
                                      .order_by(message.c.seq)).mappings()
            context = [{"role": item["role"], "text": redact(item["filtered_text"])} for item in rows]
            # Scan the combined context to catch sensitive sequences split across messages.
            joined = "\n".join(item["text"] for item in context)
            if redact(joined) != joined:
                from .privacy import UnsafeText
                raise UnsafeText("Sensitive sequence across messages")
            result = {"turn_id": turn_id, "version": version, "context": context}
        self.metrics.add("chatbot_accepted_total")
        self.metrics.add("chatbot_turns_recovered_total", recovered)
        self.metrics.add("chatbot_usage_unknown_total", unknown)
        return result

    def complete_turn(self, owner, identifier, turn_id, version, reply, outcome="unavailable"):
        if outcome not in {"final", "empty", "unavailable"}:
            raise HistoryError(422, "INVALID_OUTCOME")
        filtered = redact(reply)
        with self.engine.begin() as connection:
            row = self.scope(connection, owner, identifier, lock=True)
            now = self.now(connection)
            active = connection.execute(select(turn).where(turn.c.id == turn_id,
                turn.c.conversation_id == identifier, turn.c.state == "running",
                turn.c.lease_until > now)).mappings().first()
            if row["version"] != version or active is None:
                raise HistoryError(409, "TURN_CONFLICT")
            previous = list(connection.scalars(select(message.c.filtered_text).where(
                message.c.conversation_id == identifier).order_by(message.c.seq)))
            joined = "\n".join([*previous, filtered])
            if redact(joined) != joined:
                from .privacy import UnsafeText
                raise UnsafeText("Sensitive sequence across messages")
            # Filtering may take time. Check the fence again immediately before
            # persisting a complete reply, not only when the transaction began.
            now = self.now(connection)
            if row["expires_at"] <= now:
                raise HistoryError(404, "CONVERSATION_NOT_FOUND")
            if active["lease_until"] <= now:
                raise HistoryError(409, "TURN_CONFLICT")
            seq = (connection.scalar(select(func.max(message.c.seq)).where(message.c.conversation_id == identifier)) or 0) + 1
            result = {"id": str(uuid4()), "conversation_id": identifier, "turn_id": turn_id,
                      "seq": seq, "role": "assistant", "filtered_text": filtered, "created_at": now}
            connection.execute(insert(message).values(**result))
            connection.execute(update(turn).where(turn.c.id == turn_id).values(
                state="complete", completed_at=now, outcome=outcome))
            unknown = self.finish_usage(connection, active)
            response = {"turnId": turn_id, "message": public_message(result),
                        "outcome": outcome, "remainingToday": active["remaining_today"]}
        if unknown:
            self.metrics.add("chatbot_usage_unknown_total")
        return response

    def fail_turn(self, owner, identifier, turn_id):
        with self.engine.begin() as connection:
            # Never recreate a deleted conversation, and never affect another owner.
            owned = connection.scalar(select(conversation.c.id).where(conversation.c.id == identifier,
                conversation.c.owner_id == owner).with_for_update())
            if not owned:
                return
            active = connection.execute(select(turn).where(turn.c.id == turn_id,
                turn.c.conversation_id == identifier, turn.c.state == "running")).mappings().first()
            if not active:
                return
            connection.execute(update(turn).where(turn.c.id == turn_id).values(
                state="failed", completed_at=self.now(connection), outcome="unavailable"))
            unknown = self.finish_usage(connection, active)
        if unknown:
            self.metrics.add("chatbot_usage_unknown_total")

    def finish_usage(self, connection, active):
        if active["usage_known"] is not None:
            return False
        unknown = active["reserved_tokens"] > 0
        connection.execute(update(turn).where(turn.c.id == active["id"]).values(usage_known=not unknown))
        return unknown

    def expire_turns(self, connection, identifier, now):
        rows = list(connection.execute(select(turn).where(turn.c.conversation_id == identifier,
            turn.c.state == "running", turn.c.lease_until <= now)).mappings())
        for row in rows:
            self.finish_usage(connection, row)
            connection.execute(update(turn).where(turn.c.id == row["id"]).values(
                state="failed", completed_at=now, outcome="unavailable"))
        return len(rows), sum(row["usage_known"] is None and row["reserved_tokens"] > 0 for row in rows)

    def active_turn(self, connection, owner, identifier, turn_id, version):
        row = self.scope(connection, owner, identifier, lock=True)
        active = connection.execute(select(turn).where(turn.c.id == turn_id,
            turn.c.conversation_id == identifier, turn.c.state == "running",
            turn.c.lease_until > self.now(connection))).mappings().first()
        if row["version"] != version or active is None:
            raise HistoryError(409, "TURN_CONFLICT")
        return active

    def renew_turn(self, owner, identifier, turn_id, version):
        with self.engine.begin() as connection:
            self.active_turn(connection, owner, identifier, turn_id, version)
            now = self.now(connection)
            changed = connection.execute(update(turn).where(turn.c.id == turn_id,
                turn.c.state == "running", turn.c.lease_until > now).values(
                    lease_until=now + self.turn_lease_ms))
            if changed.rowcount != 1:
                raise HistoryError(409, "TURN_CONFLICT")

    def reserve_tokens(self, owner, identifier, turn_id, version, amount):
        if type(amount) is not int or not 1 <= amount <= MAX_TURN_TOKENS:
            raise HistoryError(422, "INVALID_TOKEN_RESERVATION")
        with self.engine.begin() as connection:
            active = self.active_turn(connection, owner, identifier, turn_id, version)
            if active["reserved_tokens"]:
                if active["reserved_tokens"] != amount:
                    raise HistoryError(409, "TOKEN_RESERVATION_CONFLICT")
                return
            if active["usage_known"] is not None:
                raise HistoryError(409, "TOKEN_USAGE_FINALIZED")
            usage = (daily_usage.c.owner_id == owner) & (daily_usage.c.usage_day == active["usage_day"])
            changed = connection.execute(update(daily_usage).where(usage).values(
                reserved_tokens=daily_usage.c.reserved_tokens + amount))
            if changed.rowcount != 1:
                raise HistoryError(503, "USAGE_UNAVAILABLE")
            connection.execute(update(turn).where(turn.c.id == turn_id).values(reserved_tokens=amount))
            self.active_turn(connection, owner, identifier, turn_id, version)

    def settle_tokens(self, owner, identifier, turn_id, version, input_tokens, output_tokens):
        if any(type(value) is not int or value < 0 for value in (input_tokens, output_tokens)):
            raise HistoryError(422, "INVALID_TOKEN_USAGE")
        with self.engine.begin() as connection:
            active = self.active_turn(connection, owner, identifier, turn_id, version)
            if active["usage_known"] is not None:
                if (active["usage_known"] and active["input_tokens"] == input_tokens
                        and active["output_tokens"] == output_tokens):
                    return
                raise HistoryError(409, "TOKEN_USAGE_FINALIZED")
            if input_tokens + output_tokens > active["reserved_tokens"]:
                raise HistoryError(409, "TOKEN_RESERVATION_EXCEEDED")
            changed = connection.execute(update(daily_usage).where(daily_usage.c.owner_id == owner,
                daily_usage.c.usage_day == active["usage_day"],
                daily_usage.c.reserved_tokens >= active["reserved_tokens"]).values(
                    reserved_tokens=daily_usage.c.reserved_tokens - active["reserved_tokens"],
                    input_tokens=daily_usage.c.input_tokens + input_tokens,
                    output_tokens=daily_usage.c.output_tokens + output_tokens))
            if changed.rowcount != 1:
                raise HistoryError(503, "USAGE_UNAVAILABLE")
            connection.execute(update(turn).where(turn.c.id == turn_id).values(
                input_tokens=input_tokens, output_tokens=output_tokens, usage_known=True))
            self.active_turn(connection, owner, identifier, turn_id, version)
        self.metrics.add("chatbot_input_tokens_total", input_tokens)
        self.metrics.add("chatbot_output_tokens_total", output_tokens)
