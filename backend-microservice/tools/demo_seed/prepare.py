"""Schema preparation delegates to the schema owner's existing migration."""

import os
from pathlib import Path
import re
import sys

from core import BACKEND, dataset_rows, run
from sql import SeedError, ident, read_source


def prepare(database, datasets):
    backup = database.backup([dataset.schema for dataset in datasets if dataset.schema])
    for dataset in datasets:
        if not dataset.schema:
            continue
        database.execute("CREATE DATABASE IF NOT EXISTS " + ident(dataset.schema)
                         + " CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;")
        if dataset.config.get("migration"):
            migration = dataset.config["migration"]
            if dataset.name != "chatbot" or migration != {
                    "python": "chatbot-service/.venv/Scripts/python.exe",
                    "directory": "chatbot-service", "revision": "002"}:
                raise SeedError("Add a reviewed migration adapter for this service, or use schema_source CREATE TABLE IF NOT EXISTS")
            python = BACKEND / migration["python"]
            if not python.exists():
                run([sys.executable, "-m", "venv", str(python.parents[1])])
            try:
                run([str(python), "-c", "import sqlalchemy,alembic,pymysql,fastapi,uvicorn"])
            except SeedError:
                run([str(python), "-m", "pip", "install", "-r", str(BACKEND / "chatbot-service/requirements.txt")], timeout=300)
            # Root is restricted to this migration subprocess, not the service runtime.
            env = {**os.environ, **database.migration_environment()}
            env["CHATBOT_DB_NAME"] = dataset.schema
            run([str(python), "-B", "-m", "alembic", "-c", str(BACKEND / "chatbot-service/alembic.ini"),
                 "upgrade", migration["revision"]], env=env)
            # The same privacy filter used by the running service validates the seed.
            run([str(python), "-B", str(Path(__file__).with_name("validate_chatbot.py"))])
        else:
            if dataset.config.get("schema_source"):
                _, _, ddl = read_source(dataset.source(dataset.config["schema_source"]).read_text(encoding="utf-8-sig"), dataset.schema)
            else:
                _, _, ddl = dataset_rows(dataset)
            if ddl:
                database.execute("USE " + ident(dataset.schema) + ";\n" + ";\n".join(ddl) + ";\n")
            for patch in dataset.config.get("schema_patches", []):
                table, column, definition = patch["table"], patch["column"], patch["definition"]
                ident(table)
                ident(column)
                source = dataset.source(patch["source"]).read_text(encoding="utf-8-sig")
                # A manifest may opt into a specific additive migration fragment.
                # Existing columns are never changed, and data UPDATEs are not run.
                fragment = "ADD COLUMN " + column + " " + definition
                normalized = " ".join(source.split()).replace("`", "")
                if (not re.fullmatch(r"[A-Za-z0-9_(),' .-]+", definition)
                        or fragment.casefold() not in normalized.casefold()
                        or ("ALTER TABLE " + table).casefold() not in normalized.casefold()):
                    raise SeedError("Schema patch must match an additive fragment in the owning service migration")
                columns = database.columns(dataset.schema)
                if column not in columns.get(table, {}):
                    database.execute("USE " + ident(dataset.schema) + ";\nALTER TABLE "
                                     + ident(table) + " ADD COLUMN " + ident(column) + " " + definition + ";\n")
    return backup
