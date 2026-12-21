import threading
import time
from collections import defaultdict, deque

from app.core.errors import AppError


class TooManyRequests(AppError):
    status_code = 429
    code = "too_many_requests"


class RateLimiter:
    """Limits requests per person or address per minute.

    Counted in memory, so each server process has its own count.
    """

    def __init__(self, per_minute: int, clock=time.monotonic, what: str = "AI requests"):
        self._what = what
        self._limit = per_minute
        self._clock = clock
        self._recent: dict[object, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, who: object) -> None:
        now = self._clock()
        with self._lock:
            recent = self._recent[who]
            while recent and recent[0] <= now - 60:
                recent.popleft()
            if len(recent) >= self._limit:
                raise TooManyRequests(f"Too many {self._what}. Wait a minute, then try again.")
            recent.append(now)
