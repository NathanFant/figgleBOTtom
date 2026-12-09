"""Mock data source: reads data/mock-servers.json.

The real format is unknown until robruntracker.com approves access, so this file is NOT
a guess at it. Each mock server repeats a fixed lifetime (open -> wipe -> reopen) on a
cycle, so opening/wipe times stay realistic whenever the bot runs, on any instance.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from ..records import ServerRecord


class MockSource:
    name = "mock"
    is_mock = True

    def __init__(self, file: Path, clock=time.time):
        self.file = Path(file)
        self.clock = clock

    def fetch_servers(self) -> list[ServerRecord]:
        raw = json.loads(self.file.read_text(encoding="utf-8"))
        now = int(self.clock())
        out = []
        for s in raw["servers"]:
            lifetime = int(s["lifetimeHours"] * 3600)
            phase = int(s["phaseHours"] * 3600)
            opened = now - ((now - phase) % lifetime)
            out.append(
                ServerRecord(
                    region=s["region"],
                    id=str(s["id"]),
                    population=int(s["population"]),
                    opened_at=opened,
                    wipe_at=opened + lifetime,
                )
            )
        return out
