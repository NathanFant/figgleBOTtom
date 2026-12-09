"""Show the next-server estimate as the bot's nickname in every server it's in.

A real rich presence needs an always-on gateway connection, which Vercel's free plan can't
keep open, so the 15-minute schedule (/api/tick) updates the nickname instead. Example:
"Next EU 18:40 · US 21:15 UTC". Nicknames can't hold links or Discord timestamps, so times
are in one fixed timezone (NICK_TIMEZONE, default UTC) and the bot's About Me carries the
robruntracker.com credit (scripts/register_commands.py sets it).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .config import REGIONS
from .discord_api import DiscordError
from .prediction import Prediction, predict_region

log = logging.getLogger(__name__)

NICKS_KEY = "robrun:nicks"  # hash: guild_id -> nickname last set
MAX_NICK = 32


def _tz(name: str):
    try:
        return ZoneInfo(name)
    except Exception:
        return timezone.utc


def _when(p: Prediction | None, now: int, tz) -> str:
    if p is None:
        return "?"
    if p.overdue:
        return "now"
    dt = datetime.fromtimestamp(p.expected_at, tz)
    if p.expected_at - now < 20 * 3600:
        return dt.strftime("%H:%M")
    return dt.strftime("%a %H:%M")


def build_nick(preds: dict[str, Prediction | None], now: int, tz_name: str = "UTC", is_mock: bool = False) -> str | None:
    """None when there's nothing to show (resets to the bot's own name)."""
    if all(p is None for p in preds.values()):
        return None
    tz = _tz(tz_name)
    zone = datetime.fromtimestamp(now, tz).tzname() or "UTC"
    parts = [f"{r.split('-')[0]} {_when(preds.get(r), now, tz)}" for r in REGIONS]
    lead = "MOCK" if is_mock else "Next"
    for nick in (
        f"{lead} {' · '.join(parts)} {zone}",
        f"{lead} {'·'.join(parts)} {zone}",
        f"{'·'.join(parts)} {zone}",
        "·".join(parts),
    ):
        if len(nick) <= MAX_NICK:
            return nick
    return "·".join(parts)[:MAX_NICK]


def update_nicknames(deps, snap) -> dict:
    now = deps.now()
    preds = {r: predict_region(deps.store, r, now) for r in REGIONS}
    nick = build_nick(preds, now, deps.settings.nick_timezone, snap.is_mock if snap else False)
    result = {"nick": nick, "changed": 0, "errors": 0}
    try:
        guilds = deps.discord.list_guilds()
    except DiscordError as e:
        log.error("listing guilds failed: %s", e)
        result["errors"] += 1
        return result
    last = deps.store.hgetall(NICKS_KEY)
    for g in guilds:
        gid = g["id"]
        if last.get(gid, "") == (nick or ""):
            continue  # unchanged: don't spend a rate-limited call
        try:
            deps.discord.set_own_nick(gid, nick)
            deps.store.hset(NICKS_KEY, gid, nick or "")
            result["changed"] += 1
        except DiscordError as e:  # most likely missing the Change Nickname permission
            log.warning("setting nickname in guild %s failed: %s", gid, e)
            result["errors"] += 1
    return result
