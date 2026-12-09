"""robruntracker.com data source: placeholder until community-tier access is approved.

The endpoint URL, auth scheme and response format are NOT known yet, so none are guessed
here. Once approved:
  1. Write the endpoint/auth/format notes in notes/robruntracker-api.md.
  2. Implement fetch_servers() below: call the API with httpx (keep the timeout short,
     because slash commands must answer Discord within 3 seconds) and map each entry to a
     ServerRecord. If the API gives only an opening time, compute wipe_at here from the
     documented wipe cycle.
  3. Set DATA_SOURCE=robruntracker in the Vercel project's environment variables.

The cache (robrunbot/cache.py) makes sure this is called at most once per REFRESH_MINUTES.
"""
from __future__ import annotations

from ..records import ServerRecord


class RobruntrackerSource:
    name = "robruntracker"
    is_mock = False

    def __init__(self, api_url: str, api_key: str):
        self.api_url = api_url
        self.api_key = api_key

    def fetch_servers(self) -> list[ServerRecord]:
        raise NotImplementedError(
            "robruntracker.com source is not implemented yet (access pending). "
            "Use DATA_SOURCE=mock for now. See robrunbot/sources/robruntracker.py."
        )
