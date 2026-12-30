"""Bind U04 primitives to a previously admitted U03 turn. Not an HTTP entry point."""

from starlette.concurrency import run_in_threadpool


class HistoryGuard:
    def __init__(self, store, *, owner, conversation_id, turn_id, version):
        self.store = store
        self.args = (owner, conversation_id, turn_id, version)

    async def check(self):
        def check():
            with self.store.engine.begin() as connection:
                self.store.active_turn(connection, *self.args)
        await run_in_threadpool(check)

    async def reserve(self, amount):
        await run_in_threadpool(self.store.reserve_tokens, *self.args, amount)

    async def finish(self, usage, outcome):
        await self.check()
        if usage.known:
            await run_in_threadpool(self.store.settle_tokens, *self.args, usage.input_tokens, usage.output_tokens)
        if outcome != "final":
            owner, identifier, turn_id, _ = self.args
            await run_in_threadpool(self.store.fail_turn, owner, identifier, turn_id)
