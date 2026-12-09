from conftest import NOW, rec

from robrunbot.nickname import MAX_NICK, build_nick, update_nicknames
from robrunbot.prediction import Prediction
from robrunbot.reminders import run_tick

H = 3600


def pred(region, expected, overdue=False):
    return Prediction(region, expected, expected - H, expected + H, expected - 6 * H, 6 * H, 5, overdue)


def test_build_nick_formats():
    preds = {"EU-0": pred("EU-0", NOW + 2 * H), "US-0": None}
    nick = build_nick(preds, NOW, "UTC")
    assert nick.startswith("Next EU ") and "US ?" in nick and nick.endswith("UTC")
    assert len(nick) <= MAX_NICK
    assert build_nick(preds, NOW, "UTC", is_mock=True).startswith("MOCK ")


def test_build_nick_overdue_far_and_empty():
    preds = {"EU-0": pred("EU-0", NOW - H, overdue=True), "US-0": pred("US-0", NOW + 50 * H)}
    nick = build_nick(preds, NOW, "America/New_York")
    assert "EU now" in nick and len(nick) <= MAX_NICK
    assert build_nick({"EU-0": None, "US-0": None}, NOW) is None
    assert build_nick({"EU-0": pred("EU-0", NOW + H), "US-0": None}, NOW, "Not/AZone")  # falls back to UTC


def test_nick_only_updated_when_changed(deps, clock):
    deps.source.records = [rec(id=str(i), opened_ago=i * 6 * H, wipes_in=99 * H) for i in range(1, 6)]
    run_tick(deps)
    assert len(deps.discord.nicks) == 1 and deps.discord.nicks[0][1].startswith("MOCK EU ? · US ")
    run_tick(deps)
    assert len(deps.discord.nicks) == 1  # same text, no extra API call


def test_nick_permission_error_is_contained(deps):
    deps.source.records = [rec(id=str(i), opened_ago=i * 6 * H, wipes_in=99 * H) for i in range(1, 6)]
    deps.discord.nick_fail_status = 403
    from robrunbot.cache import get_snapshot

    snap = get_snapshot(deps.store, deps.source, 300, clock=deps.clock)
    assert update_nicknames(deps, snap)["errors"] == 1
