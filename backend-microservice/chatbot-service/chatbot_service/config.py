"""Environment-only settings. Error messages contain names, never values."""

from dataclasses import dataclass, field
from ipaddress import ip_address
import os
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
    fixture_enabled: bool = False
    instance_uuid: str = field(default_factory=lambda: str(uuid4()))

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
        fixture = os.environ.get("CHATBOT_U01_FIXTURE_ENABLED", "false").lower()
        if fixture not in {"true", "false"}:
            raise ConfigurationError("CHATBOT_U01_FIXTURE_ENABLED must be true or false")
        try:
            instance_uuid = str(UUID(os.environ.get("CHATBOT_INSTANCE_ID", str(uuid4()))))
        except ValueError:
            raise ConfigurationError("CHATBOT_INSTANCE_ID must be a UUID") from None
        return cls(token, port, host, url, fixture == "true", instance_uuid)
