"""Register the slash commands with Discord. Run again whenever robrunbot/commands.py changes.

    .venv/bin/python scripts/register_commands.py            # to DISCORD_GUILD_ID if set (instant)
    .venv/bin/python scripts/register_commands.py --global   # to every server (can take a while to appear)

Reads .env.local / .env from the project root.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env.local")
load_dotenv(ROOT / ".env")

from robrunbot.commands import COMMANDS  # noqa: E402
from robrunbot.discord_api import DiscordAPI  # noqa: E402

ABOUT_ME = (
    "Free community bot for ROB RUN EU-0 and US-0 servers: population, uptime and wipe "
    "countdowns. My nickname shows when the next server is estimated to open, guessed from "
    "past openings.\n\nServer data from https://robruntracker.com"
)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--global", dest="is_global", action="store_true", help="register globally")
    args = p.parse_args()

    token, app_id = os.environ.get("DISCORD_TOKEN"), os.environ.get("DISCORD_APPLICATION_ID")
    if not token or not app_id:
        sys.exit("Set DISCORD_TOKEN and DISCORD_APPLICATION_ID in .env.local first.")
    guild = None if args.is_global else os.environ.get("DISCORD_GUILD_ID") or None

    result = DiscordAPI(token, app_id).put_commands(COMMANDS, guild_id=guild)
    where = f"guild {guild}" if guild else "globally"
    print(f"Registered {len(result)} commands {where}: {', '.join('/' + c['name'] for c in result)}")

    # The nickname shows estimates without room for a link, so the profile carries the credit.
    api = DiscordAPI(token, app_id)
    api.set_app_description(ABOUT_ME)
    print("Updated the bot's About Me.")


if __name__ == "__main__":
    main()
