"""U01 health and protected fixture boundary. No database or model imports."""

from contextlib import asynccontextmanager
import hmac
import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import Settings
from .discovery import EurekaClient

logger = logging.getLogger("chatbot.requests")
PREFIX = "/api/v1/buyer/chatbot"


def failure(request, status, code):
    return JSONResponse(
        {"error": {"code": code, "message": "Request could not be completed"},
         "requestId": request.state.request_id}, status_code=status,
    )


def create_app(settings=None, *, discovery=None):
    settings = settings or Settings.from_env()
    discovery = discovery or EurekaClient(settings)

    @asynccontextmanager
    async def lifespan(app):
        await discovery.start()
        try:
            yield
        finally:
            await discovery.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.discovery = discovery

    @app.middleware("http")
    async def boundary(request, call_next):
        request.state.request_id = str(uuid4())
        path = request.url.path
        if path == PREFIX or path.startswith(PREFIX + "/"):
            tokens = request.headers.getlist("x-gateway-token")
            owners = request.headers.getlist("x-user-id")
            if (len(tokens) != 1 or not hmac.compare_digest(
                    tokens[0].encode("utf-8"), settings.gateway_token.encode("utf-8"))
                    or len(owners) != 1 or not owners[0].strip()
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
        return {"status": "UP", "unit": "U01"}

    @app.get("/health/ready")
    async def ready():
        return JSONResponse({"status": "UP" if discovery.ready else "DOWN", "unit": "U01"},
                            status_code=200 if discovery.ready else 503)

    @app.get(PREFIX + "/conversations")
    async def conversations(request: Request):
        if not settings.fixture_enabled:
            return failure(request, 503, "U01_FIXTURE_DISABLED")
        if not discovery.ready:
            return failure(request, 503, "DISCOVERY_UNAVAILABLE")
        # Empty repository exists only in this explicit U01 fixture mode.
        params = request.query_params
        try:
            if set(params) - {"limit"} or len(params.getlist("limit")) > 1:
                raise ValueError
            value = params.get("limit", "20")
            if len(value) > 2 or not value.isascii() or not value.isdigit() or not 1 <= int(value) <= 50:
                raise ValueError
        except ValueError:
            return failure(request, 422, "INVALID_QUERY")
        response = JSONResponse({"data": {"items": [], "nextCursor": None}})
        response.headers["X-Chatbot-Fixture"] = "U01"
        return response

    return app
