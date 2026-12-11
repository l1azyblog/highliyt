"""Xotiradagi oddiy cheklov (bitta jarayon uchun). Bir nechta worker bo'lsa, Redis kerak bo'ladi."""
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request

_hits: dict[str, deque] = defaultdict(deque)
_lock = Lock()


def client_ip(request: Request) -> str:
    # nginx ortida: uvicorn --proxy-headers --forwarded-allow-ips=127.0.0.1
    return request.client.host if request.client else "unknown"


def allow(key: str, limit: int, window: float) -> bool:
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        if len(_hits) > 50_000:                      # xotira cheksiz o'smasin
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 3600]:
                del _hits[k]
        return True
