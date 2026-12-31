"""Compose admitted turns with the product tool or opt-in U07 read-only order mode."""

import time

from .config import ModelSettings
from .history import HistoryError
from .llm.core import Core, Limits
from .llm.guard import HistoryGuard
from .llm.types import Message, Text
from .products import GatewayCatalog, ProductTurn
from .orders import GatewayOrders, OrderTurn, order_intent


class ProductReplies:
    def __init__(self, model, catalog, *, model_settings=None, orders=None):
        self.model, self.catalog = model, catalog
        self.settings = model_settings or ModelSettings()
        self.orders = orders
        self.orders_enabled = orders is not None

    @classmethod
    def from_settings(cls, settings):
        from .llm.claude import create_model
        model_settings = ModelSettings.from_env()
        return cls(create_model(model_settings), GatewayCatalog(settings.gateway_base_url),
                   model_settings=model_settings,
                   orders=GatewayOrders(settings.gateway_base_url) if settings.orders_enabled else None)

    async def close(self):
        try:
            await self.catalog.close()
        finally:
            try:
                if self.orders is not None:
                    await self.orders.close()
            finally:
                close = getattr(self.model, "close", None)
                if close:
                    await close()

    async def answer(self, store, owner, conversation_id, started, *, bearer=None):
        guard = HistoryGuard(store, owner=owner, conversation_id=conversation_id,
                             turn_id=started["turn_id"], version=started["version"])
        products = ProductTurn(self.catalog, started["context"], guard)
        intent = order_intent(started["context"][-1]["text"]) if self.orders_enabled else None
        orders = OrderTurn(self.orders, intent, bearer, guard, started["context"][-1]["text"]) if intent else None
        definitions = orders.tools() if orders is not None else () if products.policy else (products.tool(),)
        core = Core(self.model, model_name=self.settings.model,
                    tools=definitions,
                    limits=Limits(tool_rounds=self.settings.max_tool_rounds))
        messages = tuple(Message(item["role"], (Text(item["text"]),)) for item in started["context"])
        began = time.monotonic()
        try:
            result = await core.run(messages, guard=guard)
            store.metrics.add("chatbot_model_requests_total", result.requests)
            store.metrics.add("chatbot_tool_calls_total", result.tool_calls)
            if result.outcome != "final":
                store.metrics.add("chatbot_reply_errors_total")
        finally:
            store.metrics.add("chatbot_reply_duration_seconds_sum", time.monotonic() - began)
            store.metrics.add("chatbot_reply_duration_seconds_count")
        if result.outcome != "final":
            if orders is not None and orders.denied:
                raise HistoryError(orders.denied, "ORDER_ACCESS_DENIED")
            raise HistoryError(503, "REPLY_UNAVAILABLE")
        await guard.check()
        # Publish source fields, never model-generated prices, stock or instructions.
        return orders.render() if orders is not None else products.render()
