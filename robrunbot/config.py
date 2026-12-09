"""Settings, read from environment variables (Vercel project env, or .env locally)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The server regions the bot covers. Add more here if the game adds them.
REGIONS = ("EU-0", "US-0")

MIN_REFRESH_MINUTES = 2

# Lead times offered by /wipe-reminders set, in minutes. Reminders are checked every
# 15 minutes (the most often a Vercel Hobby schedule can run), so shorter leads aren't useful.
REMINDER_LEADS = (30, 60, 120, 360)


@dataclass(frozen=True)
class Settings:
    discord_token: str = ""
    discord_application_id: str = ""
    discord_public_key: str = ""
    data_source: str = "mock"
    refresh_minutes: int = 5
    cron_secret: str = ""
    redis_url: str = ""
    redis_token: str = ""
    robruntracker_api_url: str = ""
    robruntracker_api_key: str = ""
    nick_timezone: str = "UTC"
    mock_file: Path = field(default=ROOT / "data" / "mock-servers.json")

    @property
    def refresh_seconds(self) -> int:
        return self.refresh_minutes * 60


def load_settings(env: dict[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env

    def get(*names: str) -> str:
        for n in names:
            if env.get(n):
                return env[n].strip()
        return ""

    try:
        refresh = int(get("REFRESH_MINUTES") or 5)
    except ValueError:
        refresh = 5

    return Settings(
        discord_token=get("DISCORD_TOKEN"),
        discord_application_id=get("DISCORD_APPLICATION_ID"),
        discord_public_key=get("DISCORD_PUBLIC_KEY"),
        data_source=(get("DATA_SOURCE") or "mock").lower(),
        refresh_minutes=max(MIN_REFRESH_MINUTES, refresh),
        cron_secret=get("CRON_SECRET"),
        # Upstash via the Vercel Marketplace sets KV_REST_API_*; a direct Upstash setup uses UPSTASH_*.
        redis_url=get("KV_REST_API_URL", "UPSTASH_REDIS_REST_URL"),
        redis_token=get("KV_REST_API_TOKEN", "UPSTASH_REDIS_REST_TOKEN"),
        robruntracker_api_url=get("ROBRUNTRACKER_API_URL"),
        robruntracker_api_key=get("ROBRUNTRACKER_API_KEY"),
        nick_timezone=get("NICK_TIMEZONE") or "UTC",
    )
