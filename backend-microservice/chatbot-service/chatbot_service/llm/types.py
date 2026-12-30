"""Provider-neutral values. No SDK, headers, credentials or request identity."""

from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal, Protocol
from uuid import uuid4


class ProviderError(Exception):
    CODES = frozenset({"bad_request", "auth", "permission", "unsupported_model", "rate_limited",
        "overloaded", "timeout", "network", "upstream", "invalid_output", "incomplete", "cancelled"})

    def __init__(self, code, *, retry_after=None):
        self.code = code if code in self.CODES else "upstream"
        self.retryable = self.code in {"rate_limited", "overloaded", "timeout", "network", "upstream"}
        self.retry_after = retry_after
        self.correlation_id = str(uuid4())
        super().__init__(self.code)


@dataclass(frozen=True)
class Usage:
    # input_tokens is normalized inclusive of cache tokens. Do not add cache twice.
    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read_tokens: int | None = 0
    cache_write_tokens: int | None = 0

    @property
    def known(self):
        return all(type(value) is int and value >= 0 for value in (
            self.input_tokens, self.output_tokens, self.cache_read_tokens, self.cache_write_tokens))


@dataclass(frozen=True)
class Text:
    text: str = field(repr=False)


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any] = field(repr=False)


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    outcome: str
    data: Any = field(repr=False)


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    content: tuple[Text | ToolCall | ToolResult, ...] = field(repr=False)


@dataclass(frozen=True)
class ToolSchema:
    name: str
    description: str
    schema: dict[str, Any] = field(repr=False)


@dataclass(frozen=True)
class ModelRequest:
    model: str
    system: str = field(repr=False)
    messages: tuple[Message, ...] = field(repr=False)
    tools: tuple[ToolSchema, ...] = ()
    max_tokens: int = 512
    timeout: float = 12
    stream: bool = False


@dataclass(frozen=True)
class ModelReply:
    finish: Literal["final", "tools", "truncated", "refused", "error"]
    content: tuple[Text | ToolCall, ...] = field(repr=False)
    usage: Usage = field(default_factory=Usage)

    @property
    def calls(self):
        return tuple(part for part in self.content if isinstance(part, ToolCall))

    @property
    def text(self):
        return "".join(part.text for part in self.content if isinstance(part, Text))


@dataclass(frozen=True)
class ModelEvent:
    kind: Literal["text_delta", "tool_ready", "usage", "completed", "failed"]
    text: str | None = field(default=None, repr=False)
    call: ToolCall | None = field(default=None, repr=False)
    usage: Usage | None = None
    reply: ModelReply | None = field(default=None, repr=False)
    error: str | None = None


class Model(Protocol):
    async def generate(self, request: ModelRequest) -> ModelReply: ...
    def events(self, request: ModelRequest) -> AsyncIterator[ModelEvent]: ...


class TurnGuard(Protocol):
    async def check(self) -> None: ...
    async def reserve(self, amount: int) -> None: ...
    async def finish(self, usage: Usage, outcome: str) -> None: ...


@dataclass(frozen=True)
class TurnResult:
    text: str = field(repr=False)
    outcome: str
    usage: Usage
    requests: int
    tool_calls: int
