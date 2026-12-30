from sqlalchemy import (BigInteger, Boolean, Column, Date, ForeignKey, ForeignKeyConstraint,
                        Index, Integer, MetaData, String, Table, Text, UniqueConstraint)
from sqlalchemy.dialects.mysql import VARCHAR

metadata = MetaData()


def string(length):
    return String(length).with_variant(VARCHAR(length, collation="utf8mb4_bin"), "mysql")


conversation = Table(
    "conversation", metadata,
    Column("id", string(36), primary_key=True),
    Column("owner_id", string(128), nullable=False),
    Column("created_at", BigInteger, nullable=False),
    Column("last_activity_at", BigInteger, nullable=False),
    Column("expires_at", BigInteger, nullable=False),
    Column("version", Integer, nullable=False, default=0),
    Index("ix_conversation_owner_activity", "owner_id", "last_activity_at", "id"),
    Index("ix_conversation_expiry", "expires_at", "id"),
    mysql_engine="InnoDB", mysql_charset="utf8mb4",
)

turn = Table(
    "turn", metadata,
    Column("id", string(36), primary_key=True),
    Column("conversation_id", string(36), ForeignKey("conversation.id", ondelete="CASCADE"), nullable=False),
    Column("request_key", string(36), nullable=False),
    Column("input_digest", string(64), nullable=False),
    Column("state", string(16), nullable=False),
    Column("lease_until", BigInteger),
    Column("created_at", BigInteger, nullable=False),
    Column("completed_at", BigInteger),
    Column("outcome", string(16)),
    Column("remaining_today", Integer),
    Column("usage_day", Date),
    Column("reserved_tokens", BigInteger, nullable=False, server_default="0"),
    Column("input_tokens", BigInteger, nullable=False, server_default="0"),
    Column("output_tokens", BigInteger, nullable=False, server_default="0"),
    Column("usage_known", Boolean),
    Index("ix_turn_state_lease", "state", "lease_until", "conversation_id"),
    UniqueConstraint("conversation_id", "request_key", name="uq_turn_request"),
    UniqueConstraint("id", "conversation_id", name="uq_turn_conversation"),
    mysql_engine="InnoDB", mysql_charset="utf8mb4",
)

message = Table(
    "message", metadata,
    Column("id", string(36), primary_key=True),
    Column("conversation_id", string(36), ForeignKey("conversation.id", ondelete="CASCADE"), nullable=False),
    Column("turn_id", string(36), nullable=False),
    Column("seq", Integer, nullable=False),
    Column("role", string(16), nullable=False),
    Column("filtered_text", Text, nullable=False),
    Column("created_at", BigInteger, nullable=False),
    ForeignKeyConstraint(["turn_id", "conversation_id"], ["turn.id", "turn.conversation_id"],
                         name="fk_message_turn", ondelete="CASCADE"),
    UniqueConstraint("conversation_id", "seq", name="uq_message_seq"),
    UniqueConstraint("turn_id", "role", name="uq_message_role"),
    mysql_engine="InnoDB", mysql_charset="utf8mb4",
)

daily_usage = Table(
    "daily_usage", metadata,
    Column("owner_id", string(128), primary_key=True),
    Column("usage_day", Date, primary_key=True),
    Column("accepted", Integer, nullable=False, server_default="0"),
    Column("reserved_tokens", BigInteger, nullable=False, server_default="0"),
    Column("input_tokens", BigInteger, nullable=False, server_default="0"),
    Column("output_tokens", BigInteger, nullable=False, server_default="0"),
    mysql_engine="InnoDB", mysql_charset="utf8mb4",
)

job_lease = Table(
    "job_lease", metadata,
    Column("name", string(64), primary_key=True),
    Column("holder", string(36), nullable=False),
    Column("lease_until", BigInteger, nullable=False),
    mysql_engine="InnoDB", mysql_charset="utf8mb4",
)
