"""Only ecommerce_chatbot is a permitted production database."""

import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from .config import ConfigurationError

SCHEMA_REVISION = "002"


def database_url():
    if os.environ.get("CHATBOT_DB_NAME", "ecommerce_chatbot") != "ecommerce_chatbot":
        raise ConfigurationError("CHATBOT_DB_NAME must be ecommerce_chatbot")
    user = os.environ.get("CHATBOT_DB_USER", "")
    password = os.environ.get("CHATBOT_DB_PASSWORD", "")
    if not user.strip() or not password:
        raise ConfigurationError("CHATBOT_DB_USER and CHATBOT_DB_PASSWORD are required")
    try:
        port = int(os.environ.get("CHATBOT_DB_PORT", "3307"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise ConfigurationError("CHATBOT_DB_PORT is invalid") from None
    host = os.environ.get("CHATBOT_DB_HOST", "127.0.0.1")
    if not host.strip() or any(c in host for c in "/@\\\n\r"):
        raise ConfigurationError("CHATBOT_DB_HOST is invalid")
    return URL.create("mysql+pymysql", username=user, password=password, host=host,
                      port=port, database="ecommerce_chatbot", query={"charset": "utf8mb4"})


def open_database():
    return create_engine(database_url(), pool_pre_ping=True, pool_size=5, max_overflow=0,
                         hide_parameters=True, echo=False,
                         connect_args={"connect_timeout": 3, "read_timeout": 5, "write_timeout": 5})


def check_schema(engine):
    with engine.connect() as connection:
        if engine.dialect.name == "mysql":
            if connection.scalar(text("SELECT DATABASE()")) != "ecommerce_chatbot":
                raise ConfigurationError("Database scope is invalid")
        versions = list(connection.scalars(text("SELECT version_num FROM alembic_version")))
        if versions != [SCHEMA_REVISION]:
            raise ConfigurationError("Chatbot migration 002 is required")
        from .tables import conversation, message, turn, daily_usage, job_lease
        for table in (conversation, turn, message, daily_usage, job_lease):
            connection.execute(table.select().limit(0))
