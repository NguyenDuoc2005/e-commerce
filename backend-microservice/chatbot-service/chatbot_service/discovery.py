"""Small Eureka REST client with a single bounded request per operation."""

import asyncio
from contextlib import suppress
import logging
import time
from urllib.parse import quote

import httpx

from .config import Settings

logger = logging.getLogger("chatbot.discovery")


class EurekaClient:
    app_name = "CHATBOT-SERVICE"

    def __init__(self, settings: Settings, *, transport=None):
        self.settings = settings
        self.instance_id = f"{settings.host}:chatbot-service:{settings.port}:{settings.instance_uuid}"
        self.client = httpx.AsyncClient(
            base_url=settings.eureka_url + "/", timeout=3.0,
            follow_redirects=False, trust_env=False, transport=transport,
            headers={"Accept": "application/json"},
        )
        self.last_success = None
        self.task = None
        self.stopping = False

    @property
    def instance_path(self):
        return f"apps/{self.app_name}/{quote(self.instance_id, safe='')}"

    @property
    def ready(self):
        return (not self.stopping and self.last_success is not None
                and time.monotonic() - self.last_success < 60)

    def payload(self, status):
        host = self.settings.host
        authority = f"[{host}]" if ":" in host else host
        base = f"http://{authority}:{self.settings.port}"
        return {"instance": {
            "instanceId": self.instance_id, "app": self.app_name,
            "hostName": host, "ipAddr": host, "status": status,
            "port": {"$": self.settings.port, "@enabled": "true"},
            "securePort": {"$": 443, "@enabled": "false"},
            "vipAddress": "chatbot-service", "secureVipAddress": "chatbot-service",
            "homePageUrl": base + "/", "statusPageUrl": base + "/health/live",
            "healthCheckUrl": base + "/health/ready",
            "dataCenterInfo": {
                "@class": "com.netflix.appinfo.InstanceInfo$DefaultDataCenterInfo",
                "name": "MyOwn",
            },
            "leaseInfo": {"renewalIntervalInSecs": 30, "durationInSecs": 90},
            "metadata": {"unit": "U02"},
        }}

    async def register(self):
        # Re-posting updates the existing instance without a persistent status override.
        for status in ("STARTING", "UP"):
            response = await self.client.post(
                f"apps/{self.app_name}", json=self.payload(status),
            )
            response.raise_for_status()
        self.last_success = time.monotonic()

    async def renew(self):
        response = await self.client.put(self.instance_path)
        if response.status_code == 404:
            self.last_success = None
            await self.register()
        else:
            response.raise_for_status()
            self.last_success = time.monotonic()

    async def attempt(self):
        try:
            if self.last_success is None:
                await self.register()
            else:
                await self.renew()
        except httpx.HTTPError:
            self.last_success = None
            logger.warning("event=eureka_unavailable")

    async def start(self):
        await self.attempt()
        self.task = asyncio.create_task(self.heartbeat())

    async def heartbeat(self):
        while True:
            await asyncio.sleep(30)
            await self.attempt()

    async def close(self):
        self.stopping = True
        self.last_success = None
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
        try:
            response = await self.client.delete(self.instance_path)
            if response.status_code != 404:
                response.raise_for_status()
        except httpx.HTTPError:
            logger.warning("event=eureka_deregister_failed")
        finally:
            await self.client.aclose()
