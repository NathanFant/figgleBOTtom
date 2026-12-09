import json

from conftest import NOW, rec
from nacl.signing import SigningKey

from robrunbot.attribution import SOURCE_NAME, SOURCE_URL
from robrunbot.cache import Snapshot, get_snapshot
from robrunbot.commands import COMMANDS, REMINDERS_KEY, handle_interaction
from robrunbot.config import ROOT, load_settings
from robrunbot.formatting import format_duration, reminder_embed, server_embed, server_list_embed
from robrunbot.records import validate
from robrunbot.reminders import run_tick
from robrunbot.sources.mock import MockSource

# ---------- attribution (license requirement) ----------


def _assert_attributed(embed):
    assert f"({SOURCE_URL})" in embed["description"], "visible link to the source is required"
    assert SOURCE_NAME in embed["footer"]["text"]


def test_every_embed_builder_attributes_source():
    snap = Snapshot(fetched_at=NOW, servers=[rec()], is_mock=False)
    _assert_attributed(server_embed(rec(), snap, NOW))
    _assert_attributed(server_list_embed("US-0", [rec()], snap, NOW))
    _assert_attributed(server_list_embed("US-0", [], snap, NOW))
    _assert_attributed(reminder_embed([rec()], snap, NOW))


def test_mock_data_is_labelled():
    snap = Snapshot(fetched_at=NOW, servers=[rec()], is_mock=True)
    assert "Mock data" in server_embed(rec(), snap, NOW)["description"]


# ---------- formatting ----------


def test_format_duration():
    assert format_duration(0) == "0m"
    assert format_duration(-50) == "0m"
    assert format_duration(59 * 60) == "59m"
    assert format_duration(3600 * 3 + 120) == "3h 2m"
    assert format_duration(86400 * 2 + 3600 * 4 + 60 * 12) == "2d 4h 12m"
    assert format_duration(86400) == "1d 0h 0m"


def test_server_embed_numbers():
    snap = Snapshot(fetched_at=NOW, servers=[], is_mock=False)
    e = server_embed(rec(), snap, NOW)
    text = json.dumps(e)
    assert "57" in text and "1d 2h 0m" in text and "5h 0m" in text
    assert f"<t:{NOW + 5 * 3600}:R>" in text


def test_server_past_wipe():
    snap = Snapshot(fetched_at=NOW, servers=[], is_mock=False)
    e = server_embed(rec(wipes_in=-60), snap, NOW)
    assert "Waiting for fresh data" in json.dumps(e)


# ---------- records / sources ----------


def test_validate():
    assert validate(rec()) is None
    assert validate(rec(region="XX")) is not None
    assert validate(rec(population=-1)) is not None
    assert validate(rec(wipes_in=-10**9)) is not None


def test_mock_source_is_valid_and_consistent():
    src = MockSource(ROOT / "data" / "mock-servers.json", clock=lambda: NOW)
    servers = src.fetch_servers()
    assert servers and all(validate(s) is None for s in servers)
    assert all(s.opened_at <= NOW < s.wipe_at for s in servers)
    later = MockSource(ROOT / "data" / "mock-servers.json", clock=lambda: NOW + 600).fetch_servers()
    assert [s.opened_at for s in servers] == [s.opened_at for s in later]  # stable across calls


def test_settings_refresh_floor():
    assert load_settings({"REFRESH_MINUTES": "1"}).refresh_minutes == 2
    assert load_settings({"REFRESH_MINUTES": "abc"}).refresh_minutes == 5
    assert load_settings({"KV_REST_API_URL": "u", "KV_REST_API_TOKEN": "t"}).redis_url == "u"


# ---------- cache: at most one fetch per refresh interval ----------


def test_cache_fetches_at_most_once_per_interval(deps, clock):
    for _ in range(5):
        assert get_snapshot(deps.store, deps.source, 300, clock=clock)
    assert deps.source.calls == 1
    clock.t += 299
    get_snapshot(deps.store, deps.source, 300, clock=clock)
    assert deps.source.calls == 1
    clock.t += 2
    get_snapshot(deps.store, deps.source, 300, clock=clock)
    assert deps.source.calls == 2


def test_cache_keeps_last_good_data_and_rate_limits_failures(deps, clock):
    get_snapshot(deps.store, deps.source, 300, clock=clock)
    deps.source.fail = True
    clock.t += 301
    snap = get_snapshot(deps.store, deps.source, 300, clock=clock)
    assert snap and snap.fetched_at == NOW
    get_snapshot(deps.store, deps.source, 300, clock=clock)
    assert deps.source.calls == 2  # failed fetch still holds the lock for the interval


def test_cache_drops_invalid_records(deps, clock):
    deps.source.records.append(rec(region="XX", id="9"))
    snap = get_snapshot(deps.store, deps.source, 300, clock=clock)
    assert all(s.region != "XX" for s in snap.servers)


# ---------- interactions ----------


def cmd(name, options=None, **extra):
    return {"type": 2, "data": {"name": name, "options": options or []}, **extra}


def test_ping(deps):
    assert handle_interaction({"type": 1}, deps) == {"type": 1}


def test_server_command(deps):
    r = handle_interaction(
        cmd("server", [{"name": "region", "value": "US-0"}, {"name": "id", "value": " 1234 "}]), deps
    )
    assert r["type"] == 4 and r["data"]["embeds"][0]["title"] == "ROB RUN US-0 · Server 1234"
    _assert_attributed(r["data"]["embeds"][0])


def test_server_not_found_is_ephemeral(deps):
    r = handle_interaction(
        cmd("server", [{"name": "region", "value": "EU-0"}, {"name": "id", "value": "1234"}]), deps
    )
    assert r["data"]["flags"] == 64 and "No EU-0 server" in r["data"]["content"]


def test_servers_command(deps):
    r = handle_interaction(cmd("servers", [{"name": "region", "value": "US-0"}]), deps)
    desc = r["data"]["embeds"][0]["description"]
    assert desc.index("1235") < desc.index("1234")  # soonest wipe first
    assert "1021" not in desc


def test_autocomplete(deps):
    r = handle_interaction(
        {
            "type": 4,
            "data": {
                "name": "server",
                "options": [
                    {"name": "region", "value": "US-0"},
                    {"name": "id", "value": "123", "focused": True},
                ],
            },
        },
        deps,
    )
    assert r["type"] == 8
    assert [c["value"] for c in r["data"]["choices"]] == ["1234", "1235"]


def _set_reminders(deps, lead=60, region=None):
    opts = [{"name": "channel", "value": "555"}, {"name": "before", "value": lead}]
    if region:
        opts.append({"name": "region", "value": region})
    return handle_interaction(
        cmd("wipe-reminders", [{"type": 1, "name": "set", "options": opts}], guild_id="g1"), deps
    )


def test_reminders_set_status_off(deps):
    r = _set_reminders(deps)
    assert "on" in r["data"]["content"] and deps.discord.posts[0][0] == "555"
    assert json.loads(deps.store.hget(REMINDERS_KEY, "g1"))["lead_minutes"] == 60
    r = handle_interaction(cmd("wipe-reminders", [{"type": 1, "name": "status"}], guild_id="g1"), deps)
    assert "<#555>" in r["data"]["content"]
    handle_interaction(cmd("wipe-reminders", [{"type": 1, "name": "off"}], guild_id="g1"), deps)
    assert deps.store.hget(REMINDERS_KEY, "g1") is None


def test_reminders_set_fails_without_channel_access(deps):
    deps.discord.fail_status = 403
    r = _set_reminders(deps)
    assert "couldn't post" in r["data"]["content"]
    assert deps.store.hget(REMINDERS_KEY, "g1") is None


def test_command_definitions_are_sane():
    names = [c["name"] for c in COMMANDS]
    assert names == ["server", "servers", "next-server", "wipe-reminders"]
    for c in COMMANDS:
        assert 1 <= len(c["description"]) <= 100


# ---------- reminders tick ----------


def test_tick_posts_once_per_wipe(deps, clock):
    _set_reminders(deps, lead=60)
    deps.discord.posts.clear()
    assert run_tick(deps)["posted"] == 1  # 1235 wipes in 40 min
    channel, embeds, _ = deps.discord.posts[0]
    assert channel == "555" and "1235" in embeds[0]["description"]
    _assert_attributed(embeds[0])
    clock.t += 15 * 60
    assert run_tick(deps)["posted"] == 0  # not repeated


def test_tick_region_filter(deps):
    _set_reminders(deps, lead=60, region="EU-0")
    deps.discord.posts.clear()
    assert run_tick(deps)["posted"] == 0


def test_tick_retries_after_failed_post(deps):
    _set_reminders(deps, lead=60)
    deps.discord.fail_status = 500
    assert run_tick(deps)["errors"] == 1
    deps.discord.fail_status = None
    assert run_tick(deps)["posted"] == 1


# ---------- HTTP layer ----------


def test_http_signature_and_tick_auth(deps, monkeypatch):
    from fastapi.testclient import TestClient

    import app as app_module
    from robrunbot.config import Settings

    key = SigningKey.generate()
    deps.settings = Settings(discord_public_key=key.verify_key.encode().hex(), cron_secret="s" * 20)
    monkeypatch.setattr(app_module, "get_deps", lambda: deps)
    client = TestClient(app_module.app)

    body = b'{"type":1}'
    stamp = "1700000000"
    sig = key.sign(stamp.encode() + body).signature.hex()
    ok = client.post(
        "/api/interactions",
        content=body,
        headers={"x-signature-ed25519": sig, "x-signature-timestamp": stamp},
    )
    assert ok.status_code == 200 and ok.json() == {"type": 1}

    bad = client.post(
        "/api/interactions",
        content=b'{"type":2}',
        headers={"x-signature-ed25519": sig, "x-signature-timestamp": stamp},
    )
    assert bad.status_code == 401

    assert client.get("/api/tick").status_code == 401
    assert client.get("/api/tick", headers={"authorization": "Bearer " + "s" * 20}).status_code == 200


def test_lead_label():
    from robrunbot.formatting import lead_label

    assert [lead_label(m) for m in (30, 60, 120, 90)] == ["30 minutes", "1 hour", "2 hours", "90 minutes"]
