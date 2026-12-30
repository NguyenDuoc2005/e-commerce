"""Compose admitted U03 turns with the U04 core and only the U05 product tool."""

from .config import ModelSettings
from .history import HistoryError
from .llm.core import Core, Limits
from .llm.guard import HistoryGuard
from .llm.types import Message, Text
from .products import GatewayCatalog, ProductTurn


class ProductReplies:
    def __init__(self, model, catalog, *, model_settings=None):
        self.model, self.catalog = model, catalog
        self.settings = model_settings or ModelSettings()

    @classmethod
    def from_settings(cls, settings):
        from .llm.claude import create_model
        model_settings = ModelSettings.from_env()
        return cls(create_model(model_settings), GatewayCatalog(settings.gateway_base_url),
                   model_settings=model_settings)

    async def close(self):
        try:
            await self.catalog.close()
        finally:
            close = getattr(self.model, "close", None)
            if close:
                await close()

    async def answer(self, store, owner, conversation_id, started):
        guard = HistoryGuard(store, owner=owner, conversation_id=conversation_id,
                             turn_id=started["turn_id"], version=started["version"])
        products = ProductTurn(self.catalog, started["context"], guard)
        core = Core(self.model, model_name=self.settings.model, tools=(products.tool(),),
                    limits=Limits(tool_rounds=self.settings.max_tool_rounds))
        messages = tuple(Message(item["role"], (Text(item["text"]),)) for item in started["context"])
        result = await core.run(messages, guard=guard)
        if result.outcome != "final":
            raise HistoryError(503, "REPLY_UNAVAILABLE")
        await guard.check()
        # Publish source fields, never model-generated prices, stock or instructions.
        return products.render()
