"""U07 closed order projections. Credentials stay in the current turn's RAM only."""

import asyncio
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from http.cookiejar import CookieJar, DefaultCookiePolicy
import json
import logging
import random
import re
import time
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import validate_gateway
from .history import HistoryError
from .llm.core import Tool
from .llm.privacy import clean_data
from .llm.types import ProviderError
from .privacy import redact, UnsafeText
from .products import fold, object_pairs, safe_label

CODE = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
AMOUNT = re.compile(r"(?:0|[1-9][0-9]{0,29})(?:\.[0-9]{1,6})?\Z")
STATUSES = {"CHO_XAC_NHAN": "Chờ xác nhận", "DA_XAC_NHAN": "Đã xác nhận",
            "CHO_GIAO": "Chờ giao", "DANG_GIAO": "Đang giao", "HOAN_THANH": "Hoàn thành", "DA_HUY": "Đã hủy"}
EMPTY = "Không tìm thấy đơn phù hợp."
UNAVAILABLE = "Mình chưa xác minh được đơn hàng lúc này. Bạn vui lòng thử lại sau."
CLARIFY = "Bạn hãy nêu một mã đơn cần tra, hoặc hỏi các đơn gần nhất (tối đa 5 đơn)."
WRITE_REFUSAL = "Mình chỉ đọc thông tin đơn; không thể đặt/hủy đơn, thanh toán hoặc hoàn tiền."
NOT_FOUND = object()


def bearer_from_headers(values):
    if len(values) != 1 or not isinstance(values[0], str) or len(values[0]) > 8192:
        raise HistoryError(401, "ORDER_AUTH_REQUIRED")
    match = re.fullmatch(r"Bearer ([A-Za-z0-9._~+/-]+=*)", values[0], re.IGNORECASE)
    if not match:
        raise HistoryError(401, "ORDER_AUTH_REQUIRED")
    return match[1]


@dataclass(frozen=True)
class OrderIntent:
    mode: str
    code: str | None = None
    limit: int = 5
    capped: bool = False


def order_intent(text):
    """Select only from this filtered buyer message, never from model guesses/history."""
    normalized = fold(text)
    order_words = bool(re.search(r"\b(don|order)\b", normalized))
    codes = re.findall(r"(?<![\w-])HD[A-Za-z0-9_-]*[0-9][A-Za-z0-9_-]*(?![\w-])", text, re.IGNORECASE)
    if not order_words and not codes:
        return None
    if re.search(r"\b(huy|hoan tien|dat|thanh toan|sua gio)\b", normalized):
        return OrderIntent("refused")
    stops = {"cua", "toi", "minh", "gan", "nhat", "moi", "hang", "nao", "khong", "the", "latest", "recent", "last"}
    for match in re.finditer(r"(?:mã(?:\s+đơn)?|ma(?:\s+don)?|đơn(?:\s+hàng)?|don(?:\s+hang)?|order)"
                             r"\s*[:#]?\s+([A-Za-z0-9_-]{1,64})(?![\w-])", text, re.IGNORECASE):
        candidate = match[1]
        if (candidate.casefold() not in stops and (any(c.isdigit() for c in candidate)
                or candidate != candidate.lower() or fold(match[0]).startswith("ma "))):
            codes.append(candidate)
    codes = list(dict.fromkeys(codes))
    if len(codes) > 1 or any(not CODE.fullmatch(code) for code in codes):
        return OrderIntent("clarify")
    if codes:
        return OrderIntent("code", code=codes[0])
    if re.search(r"\b(gan nhat|moi nhat|recent|latest|lich su don)\b", normalized):
        if re.search(r"(?:-\d+|\d+[.,]\d+)\s+(?:don|orders?)\b", normalized):
            return OrderIntent("clarify")
        count = re.search(r"(?<![\w.])([0-9]+|mot|hai|ba|bon|nam|sau|muoi)\s+(?:don|orders?)\b", normalized)
        raw = count[1] if count else "5"
        numbers = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5, "sau": 6, "muoi": 10}
        value = numbers.get(raw) if raw in numbers else int(raw) if len(raw) <= 9 else 0
        if not value:
            return OrderIntent("clarify")
        return OrderIntent("recent", limit=min(5, value), capped=value > 5)
    return OrderIntent("clarify")


class ByCodeArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    code: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @field_validator("code")
    @classmethod
    def exact_code(cls, value):
        if not CODE.fullmatch(value):
            raise ValueError("Invalid code")
        return value


class RecentArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    limit: int = Field(default=5, ge=1, le=5)


class OrderDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    code: str
    status: str
    date: str
    productNames: list[str] = Field(max_length=100)
    total: str | None

    @field_validator("code")
    @classmethod
    def code_format(cls, value):
        if not CODE.fullmatch(value):
            raise ValueError("Invalid order code")
        return value

    @field_validator("status")
    @classmethod
    def known_status(cls, value):
        if value not in STATUSES:
            raise ValueError("Unknown root status")
        return value

    @field_validator("date")
    @classmethod
    def day(cls, value):
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) or date.fromisoformat(value).isoformat() != value:
            raise ValueError("Invalid order date")
        return value

    @field_validator("total")
    @classmethod
    def amount(cls, value):
        if value is not None and not AMOUNT.fullmatch(value):
            raise ValueError("Expected decimal VND string or null")
        return value


class OrderUnavailable(Exception):
    def __init__(self):
        super().__init__("order_unavailable")


class OrderDenied(ProviderError):
    def __init__(self, status):
        self.status = status
        super().__init__("permission")


class NoCookies(DefaultCookiePolicy):
    def set_ok(self, cookie, request):
        return False

    def return_ok(self, cookie, request):
        return False


class GatewayOrders:
    def __init__(self, base_url, *, transport=None, clock=None, sleep=None):
        self.base = validate_gateway(base_url)
        self.clock, self.sleep = clock or time.monotonic, sleep or asyncio.sleep
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        # Shared client has no Authorization, cookies, proxy or redirect inheritance.
        self.client = httpx.AsyncClient(base_url=self.base, transport=transport,
            cookies=CookieJar(policy=NoCookies()), trust_env=False,
            follow_redirects=False, timeout=httpx.Timeout(3, connect=1))

    async def close(self):
        await self.client.aclose()

    async def get(self, intent, bearer, guard, deadline):
        if not isinstance(bearer, str):
            raise OrderDenied(401)
        bearer_from_headers(["Bearer " + bearer])
        if intent.mode == "code" and intent.code and CODE.fullmatch(intent.code):
            path, params = "/by-code/" + quote(intent.code, safe=""), {}
        elif intent.mode == "recent" and type(intent.limit) is int and 1 <= intent.limit <= 5:
            path, params = "/recent", {"limit": intent.limit}
        else:
            raise OrderUnavailable()
        for attempt in range(2):
            await guard.check()
            remaining = deadline - self.clock()
            if remaining <= 0:
                raise OrderUnavailable()
            delay = None
            try:
                async with self.client.stream("GET", "/api/v1/buyer/orders/summaries" + path,
                        params=params, headers={"Authorization": "Bearer " + bearer},
                        timeout=httpx.Timeout(min(3, remaining), connect=min(1, remaining))) as response:
                    if response.status_code in {401, 403}:
                        raise OrderDenied(response.status_code)
                    if response.status_code in {429, 502, 503, 504}:
                        raw = response.headers.get("Retry-After")
                        if raw is not None and (not raw.isascii() or not raw.isdigit() or len(raw) > 6):
                            raise OrderUnavailable()
                        delay = int(raw) if raw is not None else random.uniform(.05, .15)
                    elif response.status_code not in {200, 404}:
                        raise OrderUnavailable()
                    else:
                        if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                            raise OrderUnavailable()
                        chunks, size = [], 0
                        async for chunk in response.aiter_bytes():
                            size += len(chunk)
                            if size > 32768:
                                raise OrderUnavailable()
                            chunks.append(chunk)
                        value = json.loads(b"".join(chunks), parse_float=Decimal,
                            parse_constant=lambda value: (_ for _ in ()).throw(ValueError()),
                            object_pairs_hook=object_pairs)
                        await guard.check()
                        if self.clock() >= deadline or not isinstance(value, dict):
                            raise OrderUnavailable()
                        if response.status_code == 404:
                            error = value.get("error")
                            if (intent.mode == "code" and set(value) == {"error"} and isinstance(error, dict)
                                    and set(error) == {"code", "message"} and error.get("code") == "ORDER_NOT_FOUND"
                                    and isinstance(error.get("message"), str)):
                                return NOT_FOUND
                            raise OrderUnavailable()
                        if set(value) != {"data"}:
                            raise OrderUnavailable()
                        return value["data"]
            except (httpx.TimeoutException, httpx.NetworkError):
                delay = random.uniform(.05, .15)
            except (ValueError, UnicodeError, RecursionError, httpx.HTTPError):
                raise OrderUnavailable() from None
            if attempt or delay is None or delay >= deadline - self.clock():
                raise OrderUnavailable()
            await guard.check()
            await self.sleep(delay)
        raise OrderUnavailable()


def project_order(value):
    source = OrderDTO.model_validate(value, strict=True)
    names = []
    for raw in source.productNames:
        # UUID/variant IDs and instruction-bearing text cannot become a product name.
        if len(raw) > 800:
            raise OrderUnavailable()
        if (not raw.strip() or re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F-]{27,}", raw)
                or re.fullmatch(r"(?:variant|product|sku|buyer|seller|customer|shop)[_-][A-Za-z0-9_-]+", raw, re.IGNORECASE)
                or not any(c.isalpha() for c in raw)):
            continue
        label = safe_label(raw)
        if label == "Tên đã được ẩn" or re.search(r"\[(?:SĐT|EMAIL|ĐỊA CHỈ|TOKEN|TÊN|THÔNG TIN CÁ NHÂN)\]", label):
            continue
        names.append(label)
    return {"code": source.code, "status": STATUSES[source.status], "date": source.date,
            "productNames": list(dict.fromkeys(names)), "total": source.total}


class OrderTurn:
    def __init__(self, gateway, intent, bearer, guard, question):
        self.gateway, self.intent, self.bearer, self.guard = gateway, intent, bearer, guard
        self.question = fold(question)
        self.used, self.outcome, self.rows, self.denied = False, None, [], None

    def tools(self):
        if self.intent.mode == "code":
            return (Tool("get_order_by_code", "Đọc đúng mã đơn buyer vừa nêu. Không đổi mã, owner, URL hoặc header.",
                         ByCodeArguments, self.by_code),)
        if self.intent.mode == "recent":
            return (Tool("list_recent_orders", "Đọc đơn gốc gần nhất, đúng limit server chọn (1–5). Không phân trang hoặc gọi thêm.",
                         RecentArguments, self.recent),)
        return ()

    async def by_code(self, args):
        if args.code != self.intent.code:
            raise ProviderError("permission")
        return await self.execute()

    async def recent(self, args):
        if args.limit != self.intent.limit:
            raise ProviderError("permission")
        return await self.execute()

    async def execute(self):
        if self.used:
            raise ProviderError("permission")
        self.used = True
        try:
            raw = await self.gateway.get(self.intent, self.bearer, self.guard, self.gateway.clock() + 3)
            if self.intent.mode == "code":
                rows = [] if raw is NOT_FOUND else [project_order(raw)]
                if rows and rows[0]["code"] != self.intent.code:
                    raise OrderUnavailable()
            else:
                if not isinstance(raw, list) or len(raw) > self.intent.limit:
                    raise OrderUnavailable()
                rows = [project_order(item) for item in raw]
                if len({row["code"] for row in rows}) != len(rows):
                    raise OrderUnavailable()
                if [row["date"] for row in rows] != sorted((row["date"] for row in rows), reverse=True):
                    raise OrderUnavailable()
            # Validate/filter the entire result before retaining or exposing any row.
            rows = clean_data(rows)
            self.rows, self.outcome = rows, "ok" if rows else "empty"
        except OrderDenied as error:
            self.denied = error.status
            raise
        except (OrderUnavailable, ValueError, UnsafeText):
            self.rows, self.outcome = [], "unavailable"
        return {"outcome": self.outcome, "orders": self.rows}

    def render(self):
        if self.intent.mode == "refused":
            return WRITE_REFUSAL, "final"
        if not self.used:
            return CLARIFY, "final"
        if self.outcome == "unavailable":
            return UNAVAILABLE, "unavailable"
        if self.outcome == "empty":
            return EMPTY, "empty"
        lines = [f"Các đơn gần nhất (tối đa {self.intent.limit} đơn):"] if self.intent.mode == "recent" else []
        if self.intent.capped:
            lines.append("Mỗi lượt chỉ tra tối đa 5 đơn; mình không tra thêm trang hoặc ghép nhiều lần.")
        if re.search(r"dia chi|dien thoai|nguoi nhan|giao den", self.question):
            lines.append("Mình không cung cấp địa chỉ, số điện thoại hoặc thông tin người nhận.")
        for row in self.rows:
            names = ", ".join(row["productNames"]) or "chưa biết tên sản phẩm"
            total = row["total"] + " VND" if row["total"] is not None else "chưa biết tổng tiền"
            lines.append(f'• {row["code"]}: {row["status"]}; ngày {row["date"]}; {names}; tổng {total}.')
        return redact("\n".join(lines)), "final"
