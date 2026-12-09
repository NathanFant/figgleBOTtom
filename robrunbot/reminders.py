"""The 15-minute tick (/api/tick, run by the Vercel Schedule): wipe reminders and the nickname estimate."""
from __future__ import annotations

import json
import logging

from .cache import Snapshot
from .commands import REMINDERS_KEY, _snapshot
from .deps import Deps
from .discord_api import DiscordError
from .formatting import reminder_embed
from .nickname import update_nicknames
from .records import ServerRecord

log = logging.getLogger(__name__)

SENT_TTL_EXTRA = 2 * 86400  # keep "already sent" markers a while after the wipe


def due_servers(snap: Snapshot, cfg: dict, now: int) -> list[ServerRecord]:
    lead = cfg["lead_minutes"] * 60
    region = cfg.get("region")
    return [
        s
        for s in snap.servers
        if (region is None or s.region == region) and 0 < s.wipe_at - now <= lead
    ]


def run_tick(deps: Deps) -> dict:
    now = deps.now()
    snap = _snapshot(deps)
    configs = deps.store.hgetall(REMINDERS_KEY)
    summary = {"guilds": len(configs), "posted": 0, "errors": 0}
    if snap:
        summary["nickname"] = update_nicknames(deps, snap)
    if not snap or not configs:
        return summary

    for guild_id, raw in configs.items():
        cfg = json.loads(raw)
        fresh = []
        for s in due_servers(snap, cfg, now):
            # One reminder per guild per server per wipe, even across overlapping runs.
            key = f"robrun:sent:{guild_id}:{s.region}:{s.id}:{s.wipe_at}"
            if deps.store.set(key, "1", ex=cfg["lead_minutes"] * 60 + SENT_TTL_EXTRA, nx=True):
                fresh.append((key, s))
        if not fresh:
            continue
        try:
            deps.discord.post_message(cfg["channel_id"], embeds=[reminder_embed([s for _, s in fresh], snap, now)])
            summary["posted"] += 1
        except DiscordError as e:
            summary["errors"] += 1
            log.error("reminder for guild %s failed: %s", guild_id, e)
            for key, _ in fresh:  # let the next run try again
                deps.store.delete(key)
    return summary
