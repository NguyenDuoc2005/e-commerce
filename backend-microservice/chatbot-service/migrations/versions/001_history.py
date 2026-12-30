"""001 only. Conversation, turn and filtered messages in the chatbot database."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def varchar(length):
    return sa.String(length).with_variant(mysql.VARCHAR(length, collation="utf8mb4_bin"), "mysql")


def upgrade():
    op.create_table("conversation",
        sa.Column("id", varchar(36), primary_key=True),
        sa.Column("owner_id", varchar(128), nullable=False),
        sa.Column("created_at", sa.BigInteger, nullable=False),
        sa.Column("last_activity_at", sa.BigInteger, nullable=False),
        sa.Column("expires_at", sa.BigInteger, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4")
    op.create_index("ix_conversation_owner_activity", "conversation", ["owner_id", "last_activity_at", "id"])
    op.create_index("ix_conversation_expiry", "conversation", ["expires_at", "id"])
    op.create_table("turn",
        sa.Column("id", varchar(36), primary_key=True),
        sa.Column("conversation_id", varchar(36), sa.ForeignKey("conversation.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_key", varchar(36), nullable=False),
        sa.Column("input_digest", varchar(64), nullable=False),
        sa.Column("state", varchar(16), nullable=False),
        sa.Column("lease_until", sa.BigInteger),
        sa.Column("created_at", sa.BigInteger, nullable=False),
        sa.Column("completed_at", sa.BigInteger),
        sa.Column("outcome", varchar(16)),
        sa.Column("remaining_today", sa.Integer),
        sa.UniqueConstraint("conversation_id", "request_key", name="uq_turn_request"),
        sa.UniqueConstraint("id", "conversation_id", name="uq_turn_conversation"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4")
    op.create_table("message",
        sa.Column("id", varchar(36), primary_key=True),
        sa.Column("conversation_id", varchar(36), sa.ForeignKey("conversation.id", ondelete="CASCADE"), nullable=False),
        sa.Column("turn_id", varchar(36), nullable=False),
        sa.Column("seq", sa.Integer, nullable=False),
        sa.Column("role", varchar(16), nullable=False),
        sa.Column("filtered_text", sa.Text, nullable=False),
        sa.Column("created_at", sa.BigInteger, nullable=False),
        sa.ForeignKeyConstraint(["turn_id", "conversation_id"], ["turn.id", "turn.conversation_id"],
                                name="fk_message_turn", ondelete="CASCADE"),
        sa.UniqueConstraint("conversation_id", "seq", name="uq_message_seq"),
        sa.UniqueConstraint("turn_id", "role", name="uq_message_role"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4")


def downgrade():
    # Data deletion is intentionally never an implicit rollback operation.
    raise RuntimeError("Destructive downgrade is disabled. Restore a reviewed backup instead.")
