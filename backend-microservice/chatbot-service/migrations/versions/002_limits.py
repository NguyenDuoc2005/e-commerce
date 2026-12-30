"""Quota, token counters and maintenance lease. Preserve U02 accepted turns."""

from collections import Counter
from datetime import datetime, timedelta, timezone

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def varchar(length):
    return sa.String(length).with_variant(mysql.VARCHAR(length, collation="utf8mb4_bin"), "mysql")


def upgrade():
    op.create_table("daily_usage",
        sa.Column("owner_id", varchar(128), primary_key=True),
        sa.Column("usage_day", sa.Date, primary_key=True),
        sa.Column("accepted", sa.Integer, nullable=False, server_default="0"),
        sa.Column("reserved_tokens", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("input_tokens", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.BigInteger, nullable=False, server_default="0"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4")
    op.create_table("job_lease",
        sa.Column("name", varchar(64), primary_key=True),
        sa.Column("holder", varchar(36), nullable=False),
        sa.Column("lease_until", sa.BigInteger, nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4")
    for column in (sa.Column("usage_day", sa.Date),
                   sa.Column("reserved_tokens", sa.BigInteger, nullable=False, server_default="0"),
                   sa.Column("input_tokens", sa.BigInteger, nullable=False, server_default="0"),
                   sa.Column("output_tokens", sa.BigInteger, nullable=False, server_default="0"),
                   sa.Column("usage_known", sa.Boolean)):
        op.add_column("turn", column)
    op.create_index("ix_turn_state_lease", "turn", ["state", "lease_until", "conversation_id"])
    connection = op.get_bind()
    turns = sa.table("turn", sa.column("id"), sa.column("conversation_id"),
                     sa.column("created_at"), sa.column("state"), sa.column("usage_day", sa.Date),
                     sa.column("lease_until"), sa.column("usage_known", sa.Boolean))
    conversations = sa.table("conversation", sa.column("id"), sa.column("owner_id"))
    counts = Counter()
    for row in connection.execute(sa.select(turns.c.id, turns.c.created_at, turns.c.state,
            conversations.c.owner_id).select_from(turns.join(conversations,
                turns.c.conversation_id == conversations.c.id))).mappings():
        day = datetime.fromtimestamp(row["created_at"] / 1000, timezone(timedelta(hours=7))).date()
        counts[(row["owner_id"], day)] += 1
        values = {"usage_day": day, "usage_known": row["state"] != "running"}
        if row["state"] == "running":
            values["lease_until"] = row["created_at"] + 60000
        connection.execute(turns.update().where(turns.c.id == row["id"]).values(**values))
    usage = sa.table("daily_usage", sa.column("owner_id"), sa.column("usage_day", sa.Date), sa.column("accepted"))
    for (owner, day), count in counts.items():
        connection.execute(usage.insert().values(owner_id=owner, usage_day=day, accepted=count))


def downgrade():
    raise RuntimeError("Destructive downgrade is disabled. Keep quota and history data.")
