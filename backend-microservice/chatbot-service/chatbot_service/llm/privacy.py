"""Copy and filter neutral context; do not let raw tool data become instructions."""

import json
import re

from ..privacy import redact, UnsafeText
from .types import Message, Text, ToolCall, ToolResult, ProviderError

FORBIDDEN_KEYS = frozenset({"userid", "ownerid", "authorization", "headers", "gatewaytoken",
    "internalservicetoken", "apikey", "password", "accesstoken", "refreshtoken",
    "phone", "phonenumber", "email", "address", "shippingaddress", "recipientname",
    "bankaccount", "cardnumber", "cccd", "cmnd"})

PRICE_KEYS = frozenset({"minPrice", "maxPrice", "priceVnd", "total"})


def scan_value(key, value):
    # Preserve separate typed business amounts when scanning across fields: two
    # six-digit prices are not one twelve-digit personal identifier. Keep scanning
    # the number itself, including a sensitive prefix in preceding free text.
    if key in PRICE_KEYS and isinstance(value, str) and re.fullmatch(
            r"(?:0|[1-9][0-9]{0,29})(?:\.[0-9]{1,6})?", value):
        return value + " VND"
    return value


def data_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from data_strings(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from data_strings(scan_value(key, item))


def clean_data(value):
    strings = []
    def visit(item, depth=0, key=None):
        if depth > 8:
            raise UnsafeText("Data depth exceeds limit")
        if isinstance(item, str):
            if key == "total" and scan_value(key, item) != item:
                # U07's closed, source-validated monetary field. Retain the decimal
                # string; the currency marker only disambiguates the privacy scan.
                filtered = redact(item + " VND")[:-4]
            else:
                filtered = redact(item)
            strings.append(scan_value(key, filtered))
            return filtered
        if item is None or type(item) in (int, bool):
            return item
        if isinstance(item, list):
            return [visit(value, depth + 1) for value in item]
        if isinstance(item, dict):
            if any(not isinstance(key, str) or len(key) > 64 or
                   re.sub(r"[^a-z]", "", key.casefold()) in FORBIDDEN_KEYS for key in item):
                raise UnsafeText("Disallowed context field")
            return {key: visit(value, depth + 1, key) for key, value in item.items()}
        raise UnsafeText("Unsupported context data")
    copied = visit(value)
    if len(json.dumps(copied, ensure_ascii=False).encode()) > 16000:
        raise UnsafeText("Context data exceeds limit")
    combined = "\n".join(strings)
    if redact(combined) != combined:
        raise UnsafeText("Sensitive sequence across context fields")
    return copied


def clean_messages(messages):
    result, strings = [], []
    for item in messages:
        if not isinstance(item, Message) or item.role not in ("user", "assistant") or not item.content:
            raise ProviderError("bad_request")
        parts = []
        for part in item.content:
            if isinstance(part, Text):
                value = redact(part.text)
                strings.append(value)
                parts.append(Text(value))
            elif isinstance(part, ToolCall) and item.role == "assistant":
                value = clean_data(part.arguments)
                strings.extend(data_strings(value))
                parts.append(ToolCall(part.call_id, part.name, value))
            elif isinstance(part, ToolResult) and item.role == "user":
                value = clean_data(part.data)
                strings.extend(data_strings(value))
                parts.append(ToolResult(part.call_id, part.outcome, value))
            else:
                raise ProviderError("bad_request")
        result.append(Message(item.role, tuple(parts)))
    combined = "\n".join(strings)
    if redact(combined) != combined:
        raise UnsafeText("Sensitive sequence across messages")
    return tuple(result)
