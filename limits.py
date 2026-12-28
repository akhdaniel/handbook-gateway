import time
from dataclasses import dataclass, field


@dataclass
class Bucket:
    """Refills all the time, up to a maximum. Counts LLM tokens, not requests."""
    per_minute: int
    level: float = -1
    last: float = field(default_factory=time.monotonic)

    def __post_init__(self):
        self.level = self.per_minute if self.level < 0 else self.level

    def refill(self) -> None:
        now = time.monotonic()
        self.level = min(self.per_minute, self.level + (now - self.last) * self.per_minute / 60)
        self.last = now

    def take(self, tokens: int) -> float:
        """0 when allowed, otherwise the number of seconds to wait."""
        self.refill()
        if tokens <= self.level:
            self.level -= tokens
            return 0
        return (tokens - self.level) * 60 / self.per_minute

    def give_back(self, tokens: int) -> None:
        self.level = min(self.per_minute, self.level + tokens)


@dataclass
class Tenant:
    name: str
    bucket: Bucket
    max_parallel: int
    running: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    stopped: int = 0
