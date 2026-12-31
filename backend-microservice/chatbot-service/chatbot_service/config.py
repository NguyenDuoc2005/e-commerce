"""Environment-only settings. Error messages contain names, never values."""

from dataclasses import dataclass, field
from ipaddress import ip_address
import os
import re
from urllib.parse import urlsplit
from uuid import UUID, uuid4


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    gateway_token: str = field(repr=False)
    port: int = 8092
    host: str = "127.0.0.1"
    eureka_url: str = "http://127.0.0.1:8761/eureka"
    instance_uuid: str = field(default_factory=lambda: str(uuid4()))
    daily_limit: int = 20
    turn_lease_seconds: int = 60
    cleanup_interval_seconds: int = 3600
    llm_enabled: bool = False
    gateway_base_url: str = "http://127.0.0.1:8080"
    orders_enabled: bool = False

    @classmethod
    def from_env(cls):
        token = os.environ.get("SECURITY_GATEWAY_TOKEN", "")
        if not token.strip():
            raise ConfigurationError("SECURITY_GATEWAY_TOKEN is required")
        try:
            port = int(os.environ.get("CHATBOT_PORT", "8092"))
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            raise ConfigurationError("CHATBOT_PORT must be between 1 and 65535") from None
        host = os.environ.get("CHATBOT_HOST", "127.0.0.1")
        try:
            address = ip_address(host)
            if address.is_unspecified or address.is_multicast:
                raise ValueError
        except ValueError:
            raise ConfigurationError("CHATBOT_HOST must be a concrete IP address") from None
        url = os.environ.get("EUREKA_DEFAULT_ZONE", cls.eureka_url).rstrip("/")
        try:
            parsed = urlsplit(url)
            valid = (parsed.scheme in {"http", "https"} and parsed.hostname
                     and not parsed.username and not parsed.password
                     and not parsed.query and not parsed.fragment
                     and parsed.path.rstrip("/").endswith("/eureka"))
            _ = parsed.port
        except ValueError:
            valid = False
        if not valid:
            raise ConfigurationError("EUREKA_DEFAULT_ZONE must be an HTTP Eureka base URL")
        if os.environ.get("CHATBOT_U01_FIXTURE_ENABLED", "false").lower() != "false":
            raise ConfigurationError("CHATBOT_U01_FIXTURE_ENABLED was removed in U02")
        try:
            instance_uuid = str(UUID(os.environ.get("CHATBOT_INSTANCE_ID", str(uuid4()))))
        except ValueError:
            raise ConfigurationError("CHATBOT_INSTANCE_ID must be a UUID") from None
        limits = {}
        for name, field_name, default, maximum in (
                ("CHATBOT_DAILY_MESSAGES", "daily_limit", 20, 1000000),
                ("CHATBOT_TURN_LEASE_SECONDS", "turn_lease_seconds", 60, 3600),
                ("CHATBOT_CLEANUP_INTERVAL_SECONDS", "cleanup_interval_seconds", 3600, 86400)):
            raw = os.environ.get(name, str(default))
            if not raw.isascii() or not raw.isdigit() or len(raw) > 7 or not 1 <= int(raw) <= maximum:
                raise ConfigurationError(name + " must be a positive integer within its supported range")
            limits[field_name] = int(raw)
        enabled = os.environ.get("CHATBOT_LLM_ENABLED", "false").lower()
        if enabled not in {"true", "false"}:
            raise ConfigurationError("CHATBOT_LLM_ENABLED must be true or false")
        ModelSettings.from_env(require_key=enabled == "true")
        gateway = validate_gateway(os.environ.get("GATEWAY_BASE_URL", cls.gateway_base_url))
        orders = os.environ.get("CHATBOT_ORDERS_ENABLED", "false").lower()
        if orders not in {"true", "false"}:
            raise ConfigurationError("CHATBOT_ORDERS_ENABLED must be true or false")
        if orders == "true" and enabled != "true":
            raise ConfigurationError("CHATBOT_ORDERS_ENABLED requires CHATBOT_LLM_ENABLED=true")
        return cls(token, port, host, url, instance_uuid, **limits,
                   llm_enabled=enabled == "true", gateway_base_url=gateway, orders_enabled=orders == "true")


def validate_gateway(value):
    try:
        parsed = urlsplit(value)
        valid = (parsed.scheme in {"http", "https"} and parsed.hostname
                 and not parsed.username and not parsed.password and not parsed.query
                 and not parsed.fragment and parsed.path in {"", "/"}
                 and not any(c.isspace() or ord(c) < 32 for c in value))
        _ = parsed.port
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise ConfigurationError("GATEWAY_BASE_URL must be an HTTP origin without credentials")
    return value.rstrip("/")


@dataclass(frozen=True)
class ModelSettings:
    provider: str = "claude"
    model: str = "claude-haiku-5-5"
    api_key: str | None = field(default=None, repr=False)
    max_tool_rounds: int = 5

    def validate(self, *, require_key=True):
        if self.provider != "claude":
            raise ConfigurationError("LLM_PROVIDER is not supported in U04")
        if not isinstance(self.model, str) or not re.fullmatch(r"claude-[A-Za-z0-9][A-Za-z0-9._-]{0,92}", self.model):
            raise ConfigurationError("LLM_MODEL must be a Claude model identifier")
        if (type(self.max_tool_rounds) is not int or not 1 <= self.max_tool_rounds <= 5):
            raise ConfigurationError("CHATBOT_MAX_TOOL_ROUNDS must be between 1 and 5")
        if require_key and (not isinstance(self.api_key, str) or not self.api_key
                or not self.api_key.isascii() or any(c.isspace() for c in self.api_key) or len(self.api_key) > 1024):
            raise ConfigurationError("ANTHROPIC_API_KEY is required to construct the Claude adapter")
        return self

    @classmethod
    def from_env(cls, *, require_key=True):
        raw = os.environ.get("CHATBOT_MAX_TOOL_ROUNDS", "5")
        if not raw.isascii() or not raw.isdigit() or len(raw) != 1:
            raise ConfigurationError("CHATBOT_MAX_TOOL_ROUNDS must be between 1 and 5")
        return cls(os.environ.get("LLM_PROVIDER", "claude"),
                   os.environ.get("LLM_MODEL", "claude-haiku-5-5"),
                   os.environ.get("ANTHROPIC_API_KEY"), int(raw)).validate(require_key=require_key)
