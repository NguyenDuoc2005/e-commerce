"""Validated single-worker launcher with pre-bound socket and graceful stop file."""

import argparse
import asyncio
from contextlib import suppress
import logging
from pathlib import Path
import socket
import sys

from .config import ConfigurationError, Settings


def check_dependencies():
    import fastapi  # noqa: F401
    import httpx  # noqa: F401
    import uvicorn  # noqa: F401
    import sqlalchemy  # noqa: F401
    import alembic  # noqa: F401
    import pymysql  # noqa: F401


def bind_socket(settings):
    family = socket.AF_INET6 if ":" in settings.host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((settings.host, settings.port))
        sock.listen(128)
        sock.setblocking(False)
        return sock
    except OSError:
        sock.close()
        raise ConfigurationError("CHATBOT_PORT is unavailable") from None


async def serve(settings, sock, stop_file):
    import uvicorn
    from .app import create_app

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    logging.getLogger("anthropic").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpcore2").setLevel(logging.WARNING)
    server = uvicorn.Server(uvicorn.Config(
        create_app(settings), host=settings.host, port=settings.port,
        access_log=False, log_config=None, timeout_graceful_shutdown=8,
    ))

    async def watch_stop():
        while not server.should_exit:
            if stop_file and stop_file.exists():
                server.should_exit = True
                return
            await asyncio.sleep(0.25)

    watcher = asyncio.create_task(watch_stop())
    try:
        await server.serve(sockets=[sock])
    finally:
        watcher.cancel()
        with suppress(asyncio.CancelledError):
            await watcher


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--stop-file", type=Path)
    args = parser.parse_args()
    try:
        settings = Settings.from_env()
        check_dependencies()
        if args.stop_file and args.stop_file.exists():
            raise ConfigurationError("Stop file already exists")
        with bind_socket(settings) as sock:
            if args.check:
                from .database import open_database, check_schema
                from sqlalchemy.exc import SQLAlchemyError
                engine = open_database()
                try:
                    check_schema(engine)
                except SQLAlchemyError:
                    raise ConfigurationError("Chatbot database or migration is unavailable") from None
                finally:
                    engine.dispose()
                return 0
            asyncio.run(serve(settings, sock, args.stop_file))
        return 0
    except ConfigurationError as error:
        print(str(error), file=sys.stderr)
        return 2
    except ImportError:
        print("Chatbot dependencies are unavailable. Install requirements.txt.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
