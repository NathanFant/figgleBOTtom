import json

from conftest import NOW, rec

from robrunbot.attribution import SOURCE_URL
from robrunbot.cache import get_snapshot
from robrunbot.commands import handle_interaction
from robrunbot.prediction import (
    HISTORY_KEEP,
    opening_events,
    opening_times,
    predict_next,
    record_openings,
)
from robrunbot.store import MemoryStore

H = 3600


def test_batch_openings_count_as_one_event():
    assert opening_events([0, 60, 300, 6 * H, 6 * H + 120]) == [0, 6 * H]


def test_not_enough_history():
    assert predict_next("US-0", [], NOW) is None
    assert predict_next("US-0", [NOW - 10 * H, NOW - 4 * H], NOW) is None  # one gap only


def test_regular_schedule():
    times = [NOW - k * 6 * H for k in range(1, 6)]  # every 6h, last one 6h ago
    p = predict_next("US-0", times, NOW - 2 * H)
    assert p.typical_gap == 6 * H
    assert p.expected_at == NOW  # last + 6h
    assert p.earliest == p.latest == NOW
    assert not p.overdue and p.samples == 4 and p.confidence == "medium"


def test_irregular_schedule_range_and_overdue():
    gaps = [4 * H, 6 * H, 5 * H, 8 * H, 5 * H]
    t, times = NOW - 40 * H, []
    for g in [0] + gaps:
        t += g
        times.append(t)
    p = predict_next("EU-0", times, NOW)
    assert p.typical_gap == 5 * H
    assert p.earliest <= p.expected_at <= p.latest
    assert p.overdue == (p.expected_at < NOW)


def test_record_openings_dedupes_and_prunes():
    store = MemoryStore()
    servers = [rec(id="1", opened_ago=H), rec(id="2", opened_ago=2 * H)]
    record_openings(store, servers, NOW)
    record_openings(store, servers, NOW)
    assert len(opening_times(store, "US-0")) == 2
    # same ID reopened after a wipe keeps both openings
    record_openings(store, [rec(id="1", opened_ago=0)], NOW)
    assert len(opening_times(store, "US-0")) == 3
    # old entries are dropped
    record_openings(store, [], NOW + HISTORY_KEEP + 3 * H)
    record_openings(store, [rec(id="9", now=NOW + HISTORY_KEEP + 3 * H)], NOW + HISTORY_KEEP + 3 * H)
    assert len(opening_times(store, "US-0")) == 1


def test_fetch_records_history(deps, clock):
    get_snapshot(deps.store, deps.source, 300, clock=clock)
    assert len(opening_times(deps.store, "US-0")) == 2


def _next(deps, region="US-0"):
    return handle_interaction(
        {"type": 2, "data": {"name": "next-server", "options": [{"name": "region", "value": region}]}}, deps
    )


def test_next_server_command_without_history(deps):
    e = _next(deps)["data"]["embeds"][0]
    assert "Not enough history" in e["description"] and f"({SOURCE_URL})" in e["description"]


def test_next_server_command_with_history(deps):
    deps.source.records = [rec(id=str(i), opened_ago=i * 6 * H, wipes_in=99 * H) for i in range(1, 6)]
    e = _next(deps)["data"]["embeds"][0]
    text = json.dumps(e)
    assert "not an announcement" in text and "6h 0m" in text and f"({SOURCE_URL})" in e["description"]
