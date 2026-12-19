"""In-memory per-IP sliding window rate limiter."""
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from .config import settings


def client_ip(request: Request) -> str:
    if settings.trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            if parts:
                # proxy apni taraf se IP aakhir mein jodta hai; left wala client spoof kar sakta hai
                return parts[-min(settings.proxy_hops, len(parts))]
    return request.client.host if request.client else "unknown"


class RateLimiter:
    def __init__(self, limit_getter, window: int = 60):
        self._limit = limit_getter
        self.window = window
        self.hits: dict = defaultdict(deque)
        self._calls = 0

    def __call__(self, request: Request) -> None:
        now = time.monotonic()
        q = self.hits[client_ip(request)]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self._limit():
            retry = max(1, int(self.window - (now - q[0])))
            raise HTTPException(429, "Too many requests. Please wait a moment and try again.", headers={"Retry-After": str(retry)})
        q.append(now)
        self._calls += 1
        if self._calls % 500 == 0:
            for k in [k for k, v in self.hits.items() if not v or now - v[-1] > self.window]:
                self.hits.pop(k, None)


general_limiter = RateLimiter(lambda: settings.rate_limit_per_min)
search_limiter = RateLimiter(lambda: settings.search_limit_per_min)
contact_limiter = RateLimiter(lambda: 5, window=3600)
