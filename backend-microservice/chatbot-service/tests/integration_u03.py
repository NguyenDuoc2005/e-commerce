"""Explicit U03 integration; disposable labeled MySQL and isolated Gateway/Eureka."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

SERVICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE))


def main(*, mysql_only=False):
    label = "chatbot-u03-" + str(uuid4())
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    environment = {**os.environ, "MYSQL_PASSWORD": os.urandom(24).hex(),
                   "MYSQL_ROOT_PASSWORD": os.urandom(24).hex()}
    child_env = {**os.environ, "CHATBOT_DB_HOST": "127.0.0.1", "CHATBOT_DB_PORT": str(port),
        "CHATBOT_DB_NAME": "ecommerce_chatbot", "CHATBOT_DB_USER": "chatbot",
        "CHATBOT_DB_PASSWORD": environment["MYSQL_PASSWORD"]}
    subprocess.run(["docker", "run", "-d", "--rm", "--pull=never", "--name", label,
        "--label", "chatbot.test=" + label, "-e", "MYSQL_DATABASE=ecommerce_chatbot",
        "-e", "MYSQL_USER=chatbot", "-e", "MYSQL_PASSWORD", "-e", "MYSQL_ROOT_PASSWORD",
        "-p", f"127.0.0.1:{port}:3306", "mysql:8.4"],
        env=environment, check=True, stdout=subprocess.DEVNULL)
    try:
        os.environ.update({key: value for key, value in child_env.items() if key.startswith("CHATBOT_DB_")})
        from chatbot_service.database import open_database
        from sqlalchemy import insert, select, text
        deadline = time.monotonic() + 90
        while True:
            engine = open_database()
            try:
                with engine.connect() as connection:
                    assert connection.scalar(text("SELECT DATABASE()")) == "ecommerce_chatbot"
                break
            except SQLAlchemyError:
                if time.monotonic() >= deadline:
                    raise RuntimeError("Disposable MySQL startup timed out") from None
                time.sleep(1)
            finally:
                engine.dispose()

        def migrate(revision):
            subprocess.run([sys.executable, "-B", "-m", "alembic", "upgrade", revision],
                           env=child_env, cwd=SERVICE, check=True)

        migrate("001")
        from chatbot_service.history import HistoryStore, THIRTY_DAYS_MS
        from chatbot_service.tables import conversation, daily_usage, message, turn
        from chatbot_service.limits import usage_day
        engine = open_database()
        now, identifier, turn_id = 1800000000000, str(uuid4()), str(uuid4())
        try:
            with engine.begin() as connection:
                connection.execute(insert(conversation).values(id=identifier, owner_id="u03-legacy",
                    created_at=now, last_activity_at=now, expires_at=now + THIRTY_DAYS_MS, version=1))
                connection.execute(insert(turn).values(id=turn_id, conversation_id=identifier,
                    request_key=str(uuid4()), input_digest="a" * 64, state="running", created_at=now))
                connection.execute(insert(message).values(id=str(uuid4()), conversation_id=identifier,
                    turn_id=turn_id, seq=1, role="user", filtered_text="Legacy fixture", created_at=now))
            migrate("002")
            migrate("head")
            with engine.connect() as connection:
                assert connection.scalar(select(message.c.filtered_text).where(message.c.turn_id == turn_id)) == "Legacy fixture"
                assert connection.scalar(select(daily_usage.c.accepted).where(daily_usage.c.owner_id == "u03-legacy")) == 1
            print("PASS MySQL upgrade 001 -> 002 and repeat, legacy messages/quota preserved")
        finally:
            engine.dispose()
        from mysql_scenarios import run_mysql_scenarios
        from mysql_limits import run_mysql_limits
        run_mysql_scenarios("u03-history-fixture-token")
        run_mysql_limits()
        if not mysql_only:
            subprocess.run([sys.executable, "-B", "-u", "-c",
                "import sys; sys.path.insert(0,'tests'); from integration_u01 import main; main(limits=True)"],
                           env=child_env, cwd=SERVICE, check=True)
    finally:
        inspected = subprocess.run(["docker", "inspect", "--format",
            '{{index .Config.Labels "chatbot.test"}}', label], capture_output=True, text=True, check=True)
        if inspected.stdout.strip() != label:
            raise RuntimeError("Cannot establish ownership of the test container")
        subprocess.run(["docker", "stop", "--time", "5", label], check=True, stdout=subprocess.DEVNULL)
    print("U03 " + ("MySQL" if mysql_only else "MySQL/Gateway")
          + " integration PASS; dedicated test container stopped")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mysql-only', action='store_true')
    main(mysql_only=parser.parse_args().mysql_only)
