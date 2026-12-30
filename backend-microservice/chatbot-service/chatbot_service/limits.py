"""Transaction-local quota and token accounting. No provider or business tool calls."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from .tables import daily_usage

VIETNAM = timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh")
MAX_TURN_TOKENS = 49152 + 3072


def usage_day(now):
    return datetime.fromtimestamp(now / 1000, VIETNAM).date()


def retry_after(now):
    local = datetime.fromtimestamp(now / 1000, VIETNAM)
    midnight = datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), tzinfo=VIETNAM)
    return max(1, int((midnight.timestamp() * 1000 - now + 999) // 1000))


def insert_once(connection, table, values, key):
    if connection.dialect.name == "mysql":
        from sqlalchemy.dialects.mysql import insert as mysql_insert
        statement = mysql_insert(table).values(**values)
        statement = statement.on_duplicate_key_update(**{key: table.c[key]})
    elif connection.dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        statement = sqlite_insert(table).values(**values).on_conflict_do_nothing()
    else:
        raise ValueError("Unsupported chatbot database dialect")
    connection.execute(statement)


def take_slot(connection, owner, now, limit):
    from .history import HistoryError
    day = usage_day(now)
    insert_once(connection, daily_usage, {"owner_id": owner, "usage_day": day}, "owner_id")
    scope = (daily_usage.c.owner_id == owner) & (daily_usage.c.usage_day == day)
    result = connection.execute(update(daily_usage).where(scope, daily_usage.c.accepted < limit)
                                .values(accepted=daily_usage.c.accepted + 1))
    if result.rowcount != 1:
        raise HistoryError(429, "DAILY_LIMIT_REACHED", retry_after=retry_after(now))
    accepted = connection.scalar(select(daily_usage.c.accepted).where(scope))
    return day, max(0, limit - accepted)
