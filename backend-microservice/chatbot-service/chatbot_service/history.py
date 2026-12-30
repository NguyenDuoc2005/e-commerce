"""Owner-scoped history with short transactions and optimistic turn completion."""

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import time
from uuid import uuid4

from sqlalchemy import and_, delete, func, insert, or_, select, update

from .database import check_schema
from .privacy import redact
from .tables import conversation, message, turn

THIRTY_DAYS_MS = 30 * 24 * 60 * 60 * 1000


class HistoryError(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def iso(value):
    return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def metadata(row):
    return {"id": row["id"], "createdAt": iso(row["created_at"]),
            "lastActivityAt": iso(row["last_activity_at"]), "expiresAt": iso(row["expires_at"])}


def public_message(row):
    return {"id": row["id"], "role": row["role"], "text": redact(row["filtered_text"]),
            "createdAt": iso(row["created_at"])}


class HistoryStore:
    def __init__(self, engine, gateway_token, *, clock=None):
        self.engine = engine
        self.clock = clock or (lambda: int(time.time() * 1000))
        self.cursor_key = hmac.digest(gateway_token.encode(), b"chatbot-history-cursor-v1", "sha256")

    def ready(self):
        check_schema(self.engine)
        return True

    def scope(self, connection, owner, identifier, *, lock=False):
        query = select(conversation).where(conversation.c.id == identifier,
            conversation.c.owner_id == owner, conversation.c.expires_at > self.clock())
        if lock:
            query = query.with_for_update()
        row = connection.execute(query).mappings().first()
        if row is None or row["expires_at"] <= self.clock():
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
        now = self.clock()
        row = {"id": str(uuid4()), "owner_id": owner, "created_at": now,
               "last_activity_at": now, "expires_at": now + THIRTY_DAYS_MS, "version": 0}
        with self.engine.begin() as connection:
            connection.execute(insert(conversation).values(**row))
        return metadata(row)

    def conversations(self, owner, limit, cursor=None):
        before = self.decode_cursor(cursor, owner, "conversations", None)
        query = select(conversation).where(conversation.c.owner_id == owner,
                                           conversation.c.expires_at > self.clock())
        if before:
            query = query.where(or_(conversation.c.last_activity_at < before[0],
                and_(conversation.c.last_activity_at == before[0], conversation.c.id < before[1])))
        query = query.order_by(conversation.c.last_activity_at.desc(), conversation.c.id.desc()).limit(limit + 1)
        with self.engine.connect() as connection:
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
            connection.execute(delete(conversation).where(conversation.c.id == identifier,
                                                         conversation.c.owner_id == owner))

    def begin_turn(self, owner, identifier, request_key, text):
        filtered = redact(text)
        digest = hashlib.sha256(filtered.encode()).hexdigest()
        now = self.clock()
        with self.engine.begin() as connection:
            row = self.scope(connection, owner, identifier, lock=True)
            existing = connection.execute(select(turn).where(turn.c.conversation_id == identifier,
                turn.c.request_key == request_key)).mappings().first()
            if existing:
                if existing["input_digest"] != digest or existing["state"] != "complete":
                    raise HistoryError(409, "TURN_CONFLICT")
                reply = connection.execute(select(message).where(message.c.turn_id == existing["id"],
                    message.c.role == "assistant")).mappings().one()
                return {"replay": {"turnId": existing["id"], "message": public_message(reply),
                                  "outcome": existing["outcome"], "remainingToday": None}}
            running = connection.scalar(select(turn.c.id).where(turn.c.conversation_id == identifier,
                                                               turn.c.state == "running").limit(1))
            if running:
                raise HistoryError(409, "TURN_CONFLICT")
            turn_id = str(uuid4())
            version = row["version"] + 1
            seq = (connection.scalar(select(func.max(message.c.seq)).where(message.c.conversation_id == identifier)) or 0) + 1
            connection.execute(insert(turn).values(id=turn_id, conversation_id=identifier,
                request_key=request_key, input_digest=digest, state="running", created_at=now))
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
            return {"turn_id": turn_id, "version": version, "context": context}

    def complete_turn(self, owner, identifier, turn_id, version, reply):
        filtered = redact(reply)
        now = self.clock()
        with self.engine.begin() as connection:
            row = self.scope(connection, owner, identifier, lock=True)
            active = connection.execute(select(turn).where(turn.c.id == turn_id,
                turn.c.conversation_id == identifier, turn.c.state == "running")).mappings().first()
            if row["version"] != version or active is None:
                raise HistoryError(409, "TURN_CONFLICT")
            previous = list(connection.scalars(select(message.c.filtered_text).where(
                message.c.conversation_id == identifier).order_by(message.c.seq)))
            joined = "\n".join([*previous, filtered])
            if redact(joined) != joined:
                from .privacy import UnsafeText
                raise UnsafeText("Sensitive sequence across messages")
            seq = (connection.scalar(select(func.max(message.c.seq)).where(message.c.conversation_id == identifier)) or 0) + 1
            result = {"id": str(uuid4()), "conversation_id": identifier, "turn_id": turn_id,
                      "seq": seq, "role": "assistant", "filtered_text": filtered, "created_at": now}
            connection.execute(insert(message).values(**result))
            connection.execute(update(turn).where(turn.c.id == turn_id).values(
                state="complete", completed_at=now, outcome="unavailable"))
            return {"turnId": turn_id, "message": public_message(result),
                    "outcome": "unavailable", "remainingToday": None}

    def fail_turn(self, owner, identifier, turn_id):
        with self.engine.begin() as connection:
            # Never recreate a deleted conversation, and never affect another owner.
            owned = select(conversation.c.id).where(conversation.c.id == identifier,
                                                   conversation.c.owner_id == owner)
            connection.execute(update(turn).where(turn.c.id == turn_id,
                turn.c.conversation_id.in_(owned), turn.c.state == "running").values(state="failed"))
