import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from robrunbot.config import Settings  # noqa: E402
from robrunbot.deps import Deps  # noqa: E402
from robrunbot.discord_api import DiscordError  # noqa: E402
from robrunbot.records import ServerRecord  # noqa: E402
from robrunbot.store import MemoryStore  # noqa: E402

NOW = 1_800_000_000


class Clock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        return self.t


class FakeSource:
    name = "fake"
    is_mock = True

    def __init__(self, records):
        self.records = records
        self.calls = 0
        self.fail = False

    def fetch_servers(self):
        self.calls += 1
        if self.fail:
            raise RuntimeError("upstream down")
        return list(self.records)


class FakeDiscord:
    def __init__(self):
        self.posts = []
        self.fail_status = None
        self.guilds = [{"id": "g1"}]
        self.nicks = []
        self.nick_fail_status = None

    def list_guilds(self):
        return self.guilds

    def set_own_nick(self, guild_id, nick):
        if self.nick_fail_status:
            raise DiscordError(self.nick_fail_status, "no perms")
        self.nicks.append((guild_id, nick))

    def post_message(self, channel_id, *, embeds=None, content=None):
        if self.fail_status:
            raise DiscordError(self.fail_status, "nope")
        self.posts.append((channel_id, embeds, content))
        return {}


def rec(region="US-0", id="1234", population=57, opened_ago=3600 * 26, wipes_in=3600 * 5, now=NOW):
    return ServerRecord(region, id, population, now - opened_ago, now + wipes_in)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def deps(clock):
    source = FakeSource(
        [
            rec(),
            rec(id="1235", population=3, wipes_in=40 * 60),
            rec(region="EU-0", id="1021", population=48, wipes_in=3600 * 30),
        ]
    )
    return Deps(
        settings=Settings(refresh_minutes=5),
        store=MemoryStore(clock=clock),
        source=source,
        discord=FakeDiscord(),
        clock=clock,
    )
