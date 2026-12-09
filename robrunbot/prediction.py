"""Estimate when the next server opens in a region, from the openings seen so far.

Every successful fetch records each server's real opening time (robrunbot/cache.py calls
record_openings), so history builds up on its own. Servers that open within
BATCH_WINDOW of each other count as one opening event. The estimate is the last event plus
the median gap between recent events, with the middle half of the gaps as the likely range.
It's a statistical guess, and it says so wherever it's shown.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass

from .records import ServerRecord

OPENINGS_KEY = "robrun:openings:{region}"  # hash: server id -> opened_at
BATCH_WINDOW = 10 * 60          # openings this close together are one event
HISTORY_KEEP = 60 * 86400       # forget openings older than this
RECENT_GAPS = 20                # only the most recent gaps reflect the current schedule
MIN_GAPS = 2                    # fewer gaps than this: not enough to estimate


@dataclass(frozen=True)
class Prediction:
    region: str
    expected_at: int         # best estimate
    earliest: int            # middle-half range of the gaps
    latest: int
    last_opened_at: int
    typical_gap: int         # median gap, seconds
    samples: int             # gaps the estimate is based on
    overdue: bool            # expected time has passed with no new server seen

    @property
    def confidence(self) -> str:
        if self.samples >= 8:
            return "high"
        if self.samples >= 4:
            return "medium"
        return "low"


def record_openings(store, servers: list[ServerRecord], now: int) -> None:
    by_region: dict[str, list[ServerRecord]] = {}
    for s in servers:
        by_region.setdefault(s.region, []).append(s)
    for region, items in by_region.items():
        key = OPENINGS_KEY.format(region=region)
        known = store.hgetall(key)
        for s in items:
            # A reused ID after a wipe gets a new opening time; keep each one.
            field = f"{s.id}@{s.opened_at}"
            if field not in known:
                store.hset(key, field, str(s.opened_at))
        for field, opened in known.items():
            if now - int(opened) > HISTORY_KEEP:
                store.hdel(key, field)


def opening_times(store, region: str) -> list[int]:
    return sorted(int(v) for v in store.hgetall(OPENINGS_KEY.format(region=region)).values())


def opening_events(times: list[int]) -> list[int]:
    """Collapse openings that happen together (a batch) into one event at the first one."""
    events: list[int] = []
    for t in sorted(times):
        if not events or t - events[-1] > BATCH_WINDOW:
            events.append(t)
    return events


def _quantile(sorted_vals: list[int], q: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def predict_next(region: str, times: list[int], now: int) -> Prediction | None:
    events = opening_events(times)
    gaps = [b - a for a, b in zip(events, events[1:])][-RECENT_GAPS:]
    if len(gaps) < MIN_GAPS:
        return None
    sg = sorted(gaps)
    median = int(statistics.median(sg))
    lo, hi = int(_quantile(sg, 0.25)), int(_quantile(sg, 0.75))
    last = events[-1]
    expected = last + median
    return Prediction(
        region=region,
        expected_at=expected,
        earliest=last + lo,
        latest=last + hi,
        last_opened_at=last,
        typical_gap=median,
        samples=len(gaps),
        overdue=expected < now,
    )


def predict_region(store, region: str, now: int) -> Prediction | None:
    return predict_next(region, opening_times(store, region), now)
