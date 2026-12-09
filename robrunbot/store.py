"""Key-value storage shared by every function instance.

Vercel Functions don't share memory, so the data cache and reminder settings live in
Upstash Redis (free tier, added through the Vercel Marketplace). MemoryStore is used for
tests and local runs without Redis.
"""
from __future__ import annotations

import time

import httpx


class MemoryStore:
    def __init__(self, clock=time.time):
        self.clock = clock
        self._data: dict[str, tuple[object, float | None]] = {}

    def _live(self, key):
        item = self._data.get(key)
        if item is None:
            return None
        value, expires = item
        if expires is not None and self.clock() >= expires:
            del self._data[key]
            return None
        return value

    def get(self, key: str) -> str | None:
        v = self._live(key)
        return v if isinstance(v, str) else None

    def set(self, key: str, value: str, *, ex: int | None = None, nx: bool = False) -> bool:
        if nx and self._live(key) is not None:
            return False
        self._data[key] = (value, self.clock() + ex if ex else None)
        return True

    def delete(self, key: str) -> None:
        self._data.pop(key, None)

    def hset(self, key: str, field: str, value: str) -> None:
        h = self._live(key)
        if not isinstance(h, dict):
            h = {}
        h[field] = value
        self._data[key] = (h, None)

    def hdel(self, key: str, field: str) -> None:
        h = self._live(key)
        if isinstance(h, dict):
            h.pop(field, None)

    def hget(self, key: str, field: str) -> str | None:
        h = self._live(key)
        return h.get(field) if isinstance(h, dict) else None

    def hgetall(self, key: str) -> dict[str, str]:
        h = self._live(key)
        return dict(h) if isinstance(h, dict) else {}


class UpstashStore:
    """Talks to Upstash Redis over its REST API (no extra client library needed)."""

    def __init__(self, url: str, token: str, timeout: float = 2.0):
        self.client = httpx.Client(
            base_url=url.rstrip("/"),
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
        )

    def _cmd(self, *args):
        r = self.client.post("/", json=[str(a) for a in args])
        r.raise_for_status()
        body = r.json()
        if "error" in body:
            raise RuntimeError(f"Upstash error: {body['error']}")
        return body.get("result")

    def get(self, key):
        return self._cmd("GET", key)

    def set(self, key, value, *, ex=None, nx=False) -> bool:
        args = ["SET", key, value]
        if ex:
            args += ["EX", int(ex)]
        if nx:
            args.append("NX")
        return self._cmd(*args) == "OK"

    def delete(self, key):
        self._cmd("DEL", key)

    def hset(self, key, field, value):
        self._cmd("HSET", key, field, value)

    def hdel(self, key, field):
        self._cmd("HDEL", key, field)

    def hget(self, key, field):
        return self._cmd("HGET", key, field)

    def hgetall(self, key) -> dict[str, str]:
        flat = self._cmd("HGETALL", key) or []
        return dict(zip(flat[::2], flat[1::2]))


def create_store(settings) -> MemoryStore | UpstashStore:
    if settings.redis_url and settings.redis_token:
        return UpstashStore(settings.redis_url, settings.redis_token)
    return MemoryStore()
