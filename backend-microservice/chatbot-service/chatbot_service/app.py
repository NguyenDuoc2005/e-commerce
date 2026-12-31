"""Owner-scoped JSON chat. U05 model/products are explicitly enabled at startup."""

from contextlib import asynccontextmanager
import asyncio
import hmac
import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi import Response
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from uuid import UUID

from .config import Settings
from .discovery import EurekaClient
from .database import open_database
from .history import HistoryError, HistoryStore
from .privacy import redact, UnsafeText
from .maintenance import Maintenance

logger = logging.getLogger("chatbot.requests")
PREFIX = "/api/v1/buyer/chatbot"


def failure(request, status, code):
    return JSONResponse(
        {"error": {"code": code, "message": "Request could not be completed"},
         "requestId": request.state.request_id}, status_code=status,
    )


def create_app(settings=None, *, discovery=None, history=None, responder=None, maintenance=None, replies=None):
    settings = settings or Settings.from_env()
    if settings.llm_enabled and replies is None:
        from .replies import ProductReplies
        replies = ProductReplies.from_settings(settings)
    discovery = discovery or EurekaClient(settings)
    owns_engine = history is None
    history = history or HistoryStore(open_database(), settings.gateway_token,
        daily_limit=settings.daily_limit, turn_lease_ms=settings.turn_lease_seconds * 1000)
    # Injected stores keep offline tests deterministic. Production always starts the
    # worker after the schema gate and stops it before disposing database resources.
    maintenance = maintenance or (Maintenance(history, interval_seconds=settings.cleanup_interval_seconds)
                                  if owns_engine else None)

    @asynccontextmanager
    async def lifespan(app):
        try:
            try:
                await run_in_threadpool(history.ready)
            except (SQLAlchemyError, ValueError):
                from .config import ConfigurationError
                raise ConfigurationError("Chatbot database or migration is unavailable") from None
            await discovery.start()
            if maintenance is not None:
                await maintenance.start()
            yield
        finally:
            try:
                if replies is not None:
                    await replies.close()
            finally:
                try:
                    if maintenance is not None:
                        await maintenance.close()
                finally:
                    try:
                        await discovery.close()
                    finally:
                        if owns_engine:
                            history.engine.dispose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.discovery = discovery
    app.state.history = history
    app.state.maintenance = maintenance

    @app.exception_handler(HistoryError)
    async def history_failure(request, error):
        response = failure(request, error.status, error.code)
        if error.status == 429:
            history.metrics.add("chatbot_limit_rejections_total")
            if error.retry_after is not None:
                response.headers["Retry-After"] = str(error.retry_after)
        return response

    @app.exception_handler(UnsafeText)
    async def unsafe_text(request, error):
        history.metrics.add("chatbot_privacy_rejections_total")
        return failure(request, 422, "PLEASE_REMOVE_PERSONAL_DATA")

    @app.exception_handler(RequestValidationError)
    async def validation_failure(request, error):
        return failure(request, 422, "INVALID_REQUEST")

    @app.exception_handler(SQLAlchemyError)
    async def database_failure(request, error):
        logger.warning("event=database_unavailable")
        return failure(request, 503, "DATABASE_UNAVAILABLE")

    @app.middleware("http")
    async def boundary(request, call_next):
        request.state.request_id = str(uuid4())
        path = request.url.path
        if path == PREFIX or path.startswith(PREFIX + "/"):
            tokens = request.headers.getlist("x-gateway-token")
            owners = request.headers.getlist("x-user-id")
            if (len(tokens) != 1 or not hmac.compare_digest(
                    tokens[0].encode("utf-8"), settings.gateway_token.encode("utf-8"))
                    or len(owners) != 1 or not owners[0].strip() or owners[0] != owners[0].strip()
                    or "," in owners[0] or len(owners[0]) > 128):
                response = failure(request, 401, "UNTRUSTED_REQUEST")
            else:
                request.state.owner_id = owners[0]
                response = await call_next(request)
        else:
            response = await call_next(request)
        response.headers["X-Request-Id"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        logger.info("event=request_completed request_id=%s status=%s",
                    request.state.request_id, response.status_code)
        return response

    @app.get("/health/live")
    async def live():
        return {"status": "UP", "unit": "U05" if replies is not None else "U03"}

    @app.get("/health/ready")
    def ready():
        try:
            healthy = discovery.ready and history.ready()
        except (SQLAlchemyError, ValueError):
            healthy = False
        return JSONResponse({"status": "UP" if healthy else "DOWN", "unit": "U05" if replies is not None else "U03"},
                            status_code=200 if healthy else 503)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(history.metrics.render(), media_type="text/plain; version=0.0.4")

    def check_available():
        if not discovery.ready:
            raise HistoryError(503, "DISCOVERY_UNAVAILABLE")

    def pagination(request):
        params = request.query_params
        value = params.get("limit", "20")
        if (set(params) - {"limit", "cursor"} or any(len(params.getlist(k)) > 1 for k in params)
                or len(value) > 2 or not value.isascii() or not value.isdigit()
                or not 1 <= int(value) <= 50):
            raise HistoryError(422, "INVALID_QUERY")
        return int(value), params.get("cursor")

    def identifier(value):
        try:
            if str(UUID(value)) != value:
                raise ValueError
        except ValueError:
            raise HistoryError(404, "CONVERSATION_NOT_FOUND") from None
        return value

    async def body(request, allowed):
        if request.query_params:
            raise HistoryError(422, "INVALID_QUERY")
        chunks, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > 16384:
                raise HistoryError(413, "REQUEST_TOO_LARGE")
            chunks.append(chunk)
        try:
            import json
            def unique_keys(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError
                    result[key] = value
                return result
            value = json.loads(b"".join(chunks), object_pairs_hook=unique_keys)
        except (ValueError, UnicodeError):
            raise HistoryError(422, "INVALID_BODY") from None
        if not isinstance(value, dict) or set(value) != allowed:
            raise HistoryError(422, "INVALID_BODY")
        return value

    @app.get(PREFIX + "/quota")
    def quota(request: Request):
        check_available()
        if request.query_params:
            raise HistoryError(422, "INVALID_QUERY")
        return {"data": history.quota(request.state.owner_id)}

    @app.get(PREFIX + "/conversations")
    def conversations(request: Request):
        check_available()
        limit, cursor = pagination(request)
        return {"data": history.conversations(request.state.owner_id, limit, cursor)}

    @app.post(PREFIX + "/conversations", status_code=201)
    async def create_conversation(request: Request):
        check_available()
        await body(request, set())
        return {"data": await run_in_threadpool(history.create, request.state.owner_id)}

    @app.get(PREFIX + "/conversations/{conversation_id}/messages")
    def messages(conversation_id: str, request: Request):
        check_available()
        limit, cursor = pagination(request)
        return {"data": history.messages(request.state.owner_id, identifier(conversation_id), limit, cursor)}

    @app.delete(PREFIX + "/conversations/{conversation_id}", status_code=204)
    async def remove(conversation_id: str, request: Request):
        check_available()
        if request.query_params or await request.body():
            raise HistoryError(422, "INVALID_REQUEST")
        await run_in_threadpool(history.remove, request.state.owner_id, identifier(conversation_id))
        return Response(status_code=204)

    @app.post(PREFIX + "/conversations/{conversation_id}/messages")
    async def append(conversation_id: str, request: Request):
        check_available()
        conversation_id = identifier(conversation_id)
        if "text/event-stream" in request.headers.get("accept", ""):
            raise HistoryError(406, "STREAMING_NOT_AVAILABLE")
        value = await body(request, {"text"})
        text = value["text"]
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 2000:
            raise HistoryError(422, "INVALID_TEXT")
        try:
            text.encode("utf-8")
        except UnicodeError:
            raise HistoryError(422, "INVALID_TEXT") from None
        keys = request.headers.getlist("idempotency-key")
        try:
            if len(keys) != 1 or str(UUID(keys[0])) != keys[0]:
                raise ValueError
        except ValueError:
            raise HistoryError(422, "INVALID_REQUEST_KEY") from None
        bearer = None
        if replies is not None and getattr(replies, "orders_enabled", False):
            from .orders import order_intent, bearer_from_headers
            intent = order_intent(redact(text))
            if intent and intent.mode in {"code", "recent"}:
                bearer = bearer_from_headers(request.headers.getlist("authorization"))
        # Owner/expiry is checked before exposing any history or invoking a responder.
        started = await run_in_threadpool(history.begin_turn, request.state.owner_id,
                                          conversation_id, keys[0], text)
        if "replay" in started:
            return {"data": started["replay"]}
        try:
            outcome = "unavailable"
            if replies is not None:
                reply, outcome = await replies.answer(history, request.state.owner_id, conversation_id, started,
                                                      bearer=bearer)
            else:
                # Test-only responders are injected in-process, never by environment.
                reply = (await run_in_threadpool(responder, started["context"]) if responder else
                         "Tin nhắn đã được lưu. Tính năng trả lời tự động chưa được bật.")
            result = await run_in_threadpool(history.complete_turn, request.state.owner_id,
                conversation_id, started["turn_id"], started["version"], reply, outcome)
            return {"data": result}
        except asyncio.CancelledError:
            await run_in_threadpool(history.fail_turn, request.state.owner_id, conversation_id, started["turn_id"])
            raise
        except (HistoryError, UnsafeText):
            await run_in_threadpool(history.fail_turn, request.state.owner_id, conversation_id, started["turn_id"])
            raise
        except Exception:
            await run_in_threadpool(history.fail_turn, request.state.owner_id, conversation_id, started["turn_id"])
            raise HistoryError(503, "REPLY_UNAVAILABLE") from None

    return app
