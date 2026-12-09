"""The normalized server record every data source must produce.

The rest of the bot only ever sees ServerRecord, so swapping the mock for
robruntracker.com touches nothing outside robrunbot/sources/.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .config import REGIONS


@dataclass(frozen=True)
class ServerRecord:
    region: str        # "EU-0" | "US-0"
    id: str            # server ID as shown on the in-game State Selection screen
    population: int    # current player count
    opened_at: int     # real opening time, Unix seconds
    wipe_at: int       # wipe time, Unix seconds

    @property
    def key(self) -> str:
        return record_key(self.region, self.id)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ServerRecord":
        return cls(**{k: d[k] for k in ("region", "id", "population", "opened_at", "wipe_at")})


def record_key(region: str, server_id: str) -> str:
    return f"{region}:{str(server_id).strip()}"


def validate(r: ServerRecord) -> str | None:
    """Return None if valid, otherwise the reason it isn't."""
    if r.region not in REGIONS:
        return f"unknown region {r.region!r}"
    if not isinstance(r.id, str) or not r.id.strip():
        return "missing id"
    if not isinstance(r.population, int) or isinstance(r.population, bool) or r.population < 0:
        return "bad population"
    for name in ("opened_at", "wipe_at"):
        v = getattr(r, name)
        if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
            return f"bad {name}"
    if r.wipe_at <= r.opened_at:
        return "wipe_at is not after opened_at"
    return None
