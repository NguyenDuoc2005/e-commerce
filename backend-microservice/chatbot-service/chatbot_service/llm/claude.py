"""Pinned Claude Messages boundary. SDK objects and raw stream state stay here."""

import asyncio
from importlib.metadata import version
import json
import logging
import os
import re

import anthropic
import httpx2

from ..config import ConfigurationError, ModelSettings
from ..privacy import redact, UnsafeText
from .privacy import clean_data, clean_messages
from .types import (Message, ModelEvent, ModelReply, ProviderError, Text, ToolCall,
                    ToolResult, Usage)

SDK_VERSION = "2.25.0"
API_BASE = "https://api.anthropic.com"
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
TOOL_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")


def strict_json(value):
    def pairs(items):
        result = {}
        for key, item in items:
            if key in result:
                raise ValueError()
            result[key] = item
        return result
    def invalid_constant(value):
        raise ValueError()
    return json.loads(value, object_pairs_hook=pairs, parse_constant=invalid_constant)


def usage_from(data):
    if data is None:
        return Usage()
    if not isinstance(data, dict):
        raise ProviderError("invalid_output")
    values = [data.get("input_tokens"), data.get("output_tokens"),
              data.get("cache_read_input_tokens", 0), data.get("cache_creation_input_tokens", 0)]
    if any(value is not None and (type(value) is not int or value < 0) for value in values):
        raise ProviderError("invalid_output")
    if any(value is None for value in values):
        return Usage()
    raw_input, output, read, write = values
    return Usage(raw_input + read + write, output, read, write)


def decode_reply(data):
    if not isinstance(data, dict) or not isinstance(data.get("content"), list) or len(data["content"]) > 32:
        raise ProviderError("invalid_output")
    parts, ids = [], set()
    for block in data["content"]:
        if not isinstance(block, dict):
            raise ProviderError("invalid_output")
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            parts.append(Text(block["text"]))
        elif block.get("type") == "tool_use":
            identifier, name, arguments = block.get("id"), block.get("name"), block.get("input")
            if (not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier) or identifier in ids
                    or not isinstance(name, str) or not TOOL_NAME.fullmatch(name) or not isinstance(arguments, dict)):
                raise ProviderError("invalid_output")
            ids.add(identifier)
            parts.append(ToolCall(identifier, name, arguments))
        else:
            # No server tools, thinking blocks, unknown feature or auto-resumption.
            raise ProviderError("invalid_output")
    if len(json.dumps(data["content"], ensure_ascii=False, allow_nan=False).encode()) > 64000 or len(ids) > 1:
        raise ProviderError("invalid_output")
    reason = data.get("stop_reason")
    finishes = {"end_turn": "final", "stop_sequence": "final", "tool_use": "tools",
                "max_tokens": "truncated", "refusal": "refused"}
    if reason not in finishes:
        raise ProviderError("incomplete")
    finish = finishes[reason]
    if finish == "tools" and len(ids) != 1 or finish == "final" and (ids or not any(isinstance(p, Text) and p.text for p in parts)):
        raise ProviderError("invalid_output")
    return ModelReply(finish, tuple(parts), usage_from(data.get("usage")))


class StreamAssembler:
    def __init__(self):
        self.started = self.stopped = self.ended = False
        self.blocks, self.open_blocks, self.buffers = {}, set(), {}
        self.usage, self.reason = {}, None
        self.bytes = 0

    def accept(self, event):
        if self.ended:
            raise ProviderError("invalid_output")
        kind = event.get("type")
        self.bytes += len(json.dumps(event, ensure_ascii=False).encode())
        if self.bytes > 256000:
            raise ProviderError("invalid_output")
        if kind == "ping":
            return
        if kind == "error":
            raise ProviderError("upstream")
        if kind == "message_start":
            if self.started or self.blocks or event.get("message", {}).get("content") not in ([], None):
                raise ProviderError("invalid_output")
            self.started = True
            self.usage.update(event.get("message", {}).get("usage") or {})
            return
        if not self.started:
            raise ProviderError("invalid_output")
        if kind == "content_block_start":
            index, block = event.get("index"), event.get("content_block")
            if self.stopped or type(index) is not int or index != len(self.blocks) or index >= 32 or not isinstance(block, dict):
                raise ProviderError("invalid_output")
            if block.get("type") not in ("text", "tool_use"):
                raise ProviderError("invalid_output")
            self.blocks[index] = dict(block)
            self.open_blocks.add(index)
        elif kind == "content_block_delta":
            index, delta = event.get("index"), event.get("delta", {})
            if index not in self.open_blocks or self.stopped:
                raise ProviderError("invalid_output")
            block = self.blocks[index]
            if delta.get("type") == "text_delta" and block.get("type") == "text" and isinstance(delta.get("text"), str):
                block["text"] = block.get("text", "") + delta["text"]
            elif (delta.get("type") == "input_json_delta" and block.get("type") == "tool_use"
                  and isinstance(delta.get("partial_json"), str) and block.get("input") == {}):
                self.buffers[index] = self.buffers.get(index, "") + delta["partial_json"]
            else:
                raise ProviderError("invalid_output")
        elif kind == "content_block_stop":
            index = event.get("index")
            if index not in self.open_blocks or event.get("incomplete"):
                raise ProviderError("incomplete")
            self.open_blocks.remove(index)
            # Do not parse even a completed block until message_stop confirms the turn.
        elif kind == "message_delta":
            if self.open_blocks:
                raise ProviderError("invalid_output")
            reason = event.get("delta", {}).get("stop_reason")
            if reason is not None:
                self.reason, self.stopped = reason, True
            # Values are cumulative, not deltas to add to message_start usage.
            self.usage.update(event.get("usage") or {})
        elif kind == "message_stop":
            if self.open_blocks or not self.stopped:
                raise ProviderError("incomplete")
            self.ended = True
        else:
            raise ProviderError("invalid_output")

    def reply(self):
        if not self.ended or self.open_blocks:
            raise ProviderError("incomplete")
        for index, raw in self.buffers.items():
            self.blocks[index]["input"] = strict_json(raw)
        return decode_reply({"content": list(self.blocks.values()), "stop_reason": self.reason, "usage": self.usage})


class ClaudeAdapter:
    def __init__(self, settings: ModelSettings, *, transport=None):
        settings.validate()
        if os.environ.get("ANTHROPIC_CUSTOM_HEADERS", "").strip():
            raise ConfigurationError("ANTHROPIC_CUSTOM_HEADERS is not supported by the U04 adapter")
        if version("anthropic") != SDK_VERSION:
            raise ConfigurationError("anthropic version must match the U04 lock")
        self.model = settings.model
        for name in ("anthropic", "httpx2", "httpcore2"):
            logging.getLogger(name).setLevel(logging.WARNING)
        self.http = httpx2.AsyncClient(transport=transport, trust_env=False, follow_redirects=False)
        self.client = anthropic.AsyncAnthropic(api_key=settings.api_key, base_url=API_BASE,
            max_retries=0, http_client=self.http, timeout=httpx2.Timeout(12, connect=1, pool=1))

    def payload(self, request):
        if request.model != self.model or not 1 <= request.max_tokens <= 512 or not 0 < request.timeout <= 12:
            raise ProviderError("bad_request")
        messages = []
        for item in clean_messages(request.messages):
            content = []
            for part in item.content:
                if isinstance(part, Text):
                    content.append({"type": "text", "text": part.text})
                elif isinstance(part, ToolCall):
                    content.append({"type": "tool_use", "id": part.call_id, "name": part.name, "input": part.arguments})
                elif isinstance(part, ToolResult):
                    content.append({"type": "tool_result", "tool_use_id": part.call_id,
                        "is_error": part.outcome != "ok", "content": json.dumps(part.data, ensure_ascii=False)})
            # Protocol requires tool results before accompanying text in a user turn.
            if item.role == "user":
                content.sort(key=lambda part: part["type"] != "tool_result")
            messages.append({"role": item.role, "content": content})
        payload = {"model": self.model, "system": redact(request.system), "messages": messages,
                   "max_tokens": request.max_tokens, "stream": request.stream}
        if request.tools:
            payload["tools"] = [{"name": tool.name, "description": tool.description,
                                  "input_schema": tool.schema} for tool in request.tools]
            payload["tool_choice"] = {"type": "auto", "disable_parallel_tool_use": True}
        return payload

    async def generate(self, request):
        try:
            payload = self.payload(request)
            response = await self.client.messages.create(**payload,
                timeout=httpx2.Timeout(request.timeout, connect=min(1, request.timeout), pool=min(1, request.timeout)))
            if not request.stream:
                return decode_reply(response.model_dump(exclude_unset=True, warnings=False))
            state = StreamAssembler()
            async with response:
                async for event in response:
                    state.accept(event.model_dump(exclude_unset=True, warnings=False))
            return state.reply()
        except asyncio.CancelledError:
            raise
        except anthropic.APITimeoutError:
            raise ProviderError("timeout") from None
        except anthropic.APIConnectionError:
            raise ProviderError("network") from None
        except anthropic.APIStatusError as error:
            code = {400: "bad_request", 401: "auth", 403: "permission", 404: "unsupported_model",
                    429: "rate_limited", 503: "overloaded", 529: "overloaded"}.get(error.status_code, "upstream")
            retry_after = error.response.headers.get("retry-after", "")
            retry_after = min(30, int(retry_after)) if retry_after.isdigit() and len(retry_after) < 5 else None
            raise ProviderError(code, retry_after=retry_after) from None
        except (ProviderError, UnsafeText):
            raise
        except (ValueError, TypeError, AttributeError, KeyError, IndexError):
            raise ProviderError("invalid_output") from None
        except Exception:
            raise ProviderError("upstream") from None

    async def events(self, request):
        # Buffer until a complete transport response. These internal events are not
        # an SSE endpoint and never publish unchecked fragments or partial tool JSON.
        try:
            reply = await self.generate(request)
            if reply.finish == "final":
                parts = (Text(redact(reply.text)),)
            else:
                parts = clean_messages((Message("assistant", reply.content),))[0].content
            clean_messages(request.messages + (Message("assistant", parts),))
            reply = ModelReply(reply.finish, parts, reply.usage)
            if reply.finish == "final":
                yield ModelEvent("text_delta", text=reply.text)
            elif reply.finish == "tools":
                yield ModelEvent("tool_ready", call=reply.calls[0])
            yield ModelEvent("usage", usage=reply.usage)
            yield ModelEvent("completed", reply=reply)
        except (ProviderError, UnsafeText) as error:
            yield ModelEvent("failed", error=error.code if isinstance(error, ProviderError) else "invalid_output")

    async def close(self):
        await self.client.close()


def create_model(settings=None, *, transport=None):
    settings = settings or ModelSettings.from_env()
    return ClaudeAdapter(settings, transport=transport)
