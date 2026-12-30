from alembic import context

from chatbot_service.database import open_database
from chatbot_service.tables import metadata

# A connection may be injected only by the in-process test harness. There is no
# environment setting permitting a different production database or SQLite URL.
connection = context.config.attributes.get("connection")
if connection is not None:
    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = open_database()
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
