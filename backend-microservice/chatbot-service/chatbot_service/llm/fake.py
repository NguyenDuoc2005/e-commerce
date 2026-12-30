"""In-process model fixtures only. No environment flag selects a fake in production."""

from .types import ModelEvent, ProviderError


class FakeModel:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.requests = []

    async def generate(self, request):
        self.requests.append(request)
        try:
            value = next(self.replies)
        except StopIteration:
            raise ProviderError("incomplete") from None
        if isinstance(value, BaseException):
            raise value
        if callable(value):
            value = value(request)
            if hasattr(value, "__await__"):
                value = await value
        return value

    async def events(self, request):
        try:
            reply = await self.generate(request)
            yield ModelEvent("usage", usage=reply.usage)
            yield ModelEvent("completed", reply=reply)
        except ProviderError as error:
            yield ModelEvent("failed", error=error.code)
