"""Data sources. Each exposes `name`, `is_mock` and `fetch_servers() -> list[ServerRecord]`."""
from __future__ import annotations

from typing import Protocol

from ..config import Settings
from ..records import ServerRecord


class Source(Protocol):
    name: str
    is_mock: bool

    def fetch_servers(self) -> list[ServerRecord]: ...


def create_source(settings: Settings) -> Source:
    if settings.data_source == "mock":
        from .mock import MockSource

        return MockSource(settings.mock_file)
    if settings.data_source == "robruntracker":
        from .robruntracker import RobruntrackerSource

        return RobruntrackerSource(settings.robruntracker_api_url, settings.robruntracker_api_key)
    raise ValueError(f'Unknown DATA_SOURCE "{settings.data_source}" (expected "mock" or "robruntracker")')
