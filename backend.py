"""Where the tokens come from. The gateway only knows `stream`, so the source can change."""
import asyncio
import os
import random
from collections.abc import AsyncIterator

PRICE = {"in": 0.10, "out": 0.50}          # US dollars per million tokens: Claude Haiku 5.5, December 2026


class FakeBackend:
    """A model that costs nothing: fixed words at a fixed speed. For tests and load tests."""

    def __init__(self, ttft: float = 0.15, gap: float = 0.02, error_rate: float = 0):
        self.ttft, self.gap, self.error_rate, self.produced, self.active = ttft, gap, error_rate, 0, 0

    async def stream(self, prompt: str, max_tokens: int) -> AsyncIterator[str]:
        self.active += 1
        try:
            await asyncio.sleep(self.ttft)
            if random.random() < self.error_rate:
                raise ConnectionError("a broken release, on purpose")
            for i in range(max_tokens):
                self.produced += 1
                yield f"word{i} "
                await asyncio.sleep(self.gap)
        finally:                           # also runs when the caller stops early
            self.active -= 1


class ClaudeBackend:
    def __init__(self):
        from anthropic import AsyncAnthropic
        self.client = AsyncAnthropic()

    async def stream(self, prompt: str, max_tokens: int) -> AsyncIterator[str]:
        async with self.client.messages.stream(model="claude-haiku-5-5", max_tokens=max_tokens,
                                               messages=[{"role": "user", "content": prompt}]) as s:
            async for text in s.text_stream:
                yield text


def make_backend():
    return ClaudeBackend() if os.environ.get("BACKEND") == "claude" else FakeBackend(
        error_rate=float(os.environ.get("FAKE_ERROR_RATE", 0)))
