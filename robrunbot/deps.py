"""Everything a handler needs, built once per function instance (tests build their own)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

from .config import Settings, load_settings
from .discord_api import DiscordAPI
from .sources import Source, create_source
from .store import create_store


@dataclass
class Deps:
    settings: Settings
    store: object
    source: Source
    discord: DiscordAPI
    clock: Callable[[], float] = field(default=time.time)

    def now(self) -> int:
        return int(self.clock())


_deps: Deps | None = None


def get_deps() -> Deps:
    global _deps
    if _deps is None:
        s = load_settings()
        _deps = Deps(
            settings=s,
            store=create_store(s),
            source=create_source(s),
            discord=DiscordAPI(s.discord_token, s.discord_application_id),
        )
    return _deps
