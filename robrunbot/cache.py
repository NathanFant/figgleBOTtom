"""Shared, rate-limited server data cache.

Commands read the snapshot stored in Redis. The source is called only when the snapshot is
older than REFRESH_MINUTES, and a Redis lock that lasts one refresh interval makes sure that
happens at most once per interval across all instances, even when a fetch fails.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass

from .records import ServerRecord, validate
from .prediction import record_openings

log = logging.getLogger(__name__)

SNAPSHOT_KEY = "robrun:servers:v1"
LOCK_KEY = "robrun:servers:fetch-lock"


@dataclass
class Snapshot:
    fetched_at: int
    servers: list[ServerRecord]
    is_mock: bool

    def get(self, region: str, server_id: str) -> ServerRecord | None:
        sid = str(server_id).strip()
        return next((s for s in self.servers if s.region == region and s.id == sid), None)

    def in_region(self, region: str | None) -> list[ServerRecord]:
        return [s for s in self.servers if region is None or s.region == region]


def _load(store) -> Snapshot | None:
    raw = store.get(SNAPSHOT_KEY)
    if not raw:
        return None
    d = json.loads(raw)
    return Snapshot(
        fetched_at=d["fetched_at"],
        servers=[ServerRecord.from_dict(s) for s in d["servers"]],
        is_mock=d.get("is_mock", False),
    )


def _save(store, snap: Snapshot) -> None:
    store.set(
        SNAPSHOT_KEY,
        json.dumps(
            {
                "fetched_at": snap.fetched_at,
                "servers": [s.to_dict() for s in snap.servers],
                "is_mock": snap.is_mock,
            }
        ),
    )


def get_snapshot(store, source, refresh_seconds: int, clock=time.time) -> Snapshot | None:
    """Return the freshest data allowed, fetching from the source only when due.

    Returns stale data (or None if there's never been a successful fetch) when a fetch
    isn't allowed yet or fails.
    """
    now = int(clock())
    snap = _load(store)
    if snap and snap.is_mock == source.is_mock and now - snap.fetched_at < refresh_seconds:
        return snap

    if not store.set(LOCK_KEY, str(now), ex=refresh_seconds, nx=True):
        return snap  # another instance fetched (or tried) within this interval

    try:
        records = source.fetch_servers()
    except Exception as e:  # keep serving the last good data
        log.error("fetch from %s failed: %s", source.name, e)
        return snap

    good = []
    for r in records:
        problem = validate(r)
        if problem:
            log.warning("skipping record %r: %s", r, problem)
        else:
            good.append(r)

    snap = Snapshot(fetched_at=now, servers=good, is_mock=source.is_mock)
    _save(store, snap)
    try:
        record_openings(store, good, now)
    except Exception as e:  # history is a nice-to-have; never break commands over it
        log.error("recording opening history failed: %s", e)
    return snap
