"""U02 MySQL integration wrapper. Creates and stops only a labeled test container."""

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


def main():
    label = "chatbot-u02-" + str(uuid4())
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    password = os.urandom(24).hex()
    environment = {**os.environ, "MYSQL_PASSWORD": password,
                   "MYSQL_ROOT_PASSWORD": os.urandom(24).hex()}
    child_env = {**os.environ,
        "CHATBOT_DB_HOST": "127.0.0.1", "CHATBOT_DB_PORT": str(port),
        "CHATBOT_DB_NAME": "ecommerce_chatbot", "CHATBOT_DB_USER": "chatbot",
        "CHATBOT_DB_PASSWORD": password,
    }
    # The production environment and the databases of existing containers are untouched.
    subprocess.run(["docker", "run", "-d", "--rm", "--name", label,
        "--label", "chatbot.test=" + label,
        "-e", "MYSQL_DATABASE=ecommerce_chatbot", "-e", "MYSQL_USER=chatbot",
        "-e", "MYSQL_PASSWORD", "-e", "MYSQL_ROOT_PASSWORD",
        "-p", f"127.0.0.1:{port}:3306", "mysql:8.4"],
        env=environment, check=True, stdout=subprocess.DEVNULL)
    try:
        os.environ.update({key: value for key, value in child_env.items() if key.startswith("CHATBOT_DB_")})
        from chatbot_service.database import open_database
        from sqlalchemy import text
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
        for _ in range(2):
            subprocess.run([sys.executable, "-B", "-m", "alembic", "upgrade", "head"],
                           env=child_env, cwd=SERVICE, check=True)
        from mysql_scenarios import run_mysql_scenarios
        run_mysql_scenarios("u02-mysql-fixture-token")
        # The U01 integration now exercises the migrated history rather than a fixture.
        subprocess.run([sys.executable, "-B", "-u", "tests/integration_u01.py"],
                       env=child_env, cwd=SERVICE, check=True)
    finally:
        inspected = subprocess.run(["docker", "inspect", "--format",
            '{{index .Config.Labels "chatbot.test"}}', label], capture_output=True, text=True, check=True)
        if inspected.stdout.strip() != label:
            raise RuntimeError("Cannot establish ownership of the test container")
        subprocess.run(["docker", "stop", "--time", "5", label], check=True, stdout=subprocess.DEVNULL)
    print("U02 MySQL integration PASS; dedicated test container stopped")


if __name__ == "__main__":
    main()
