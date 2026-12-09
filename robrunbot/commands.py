"""Slash command definitions and the interaction handler."""
from __future__ import annotations

import json
import logging

from .attribution import SOURCE_LINK
from .cache import get_snapshot
from .config import REGIONS, REMINDER_LEADS
from .deps import Deps
from .discord_api import DiscordError
from .formatting import COLOR, lead_label, prediction_embed, server_embed, server_list_embed, ts
from .prediction import predict_region

log = logging.getLogger(__name__)

# Interaction / response types (https://discord.com/developers/docs/interactions/receiving-and-responding)
PING, APPLICATION_COMMAND, AUTOCOMPLETE = 1, 2, 4
PONG, CHANNEL_MESSAGE, AUTOCOMPLETE_RESULT = 1, 4, 8
EPHEMERAL = 1 << 6
MANAGE_GUILD = str(1 << 5)

REMINDERS_KEY = "robrun:reminders"  # hash: guild_id -> json settings

_region_option = {
    "type": 3,
    "name": "region",
    "description": "Server region",
    "required": True,
    "choices": [{"name": r, "value": r} for r in REGIONS],
}

COMMANDS = [
    {
        "name": "server",
        "description": "Population, uptime and wipe countdown for a ROB RUN server",
        "options": [
            _region_option,
            {
                "type": 3,
                "name": "id",
                "description": "Server ID from the State Selection screen",
                "required": True,
                "autocomplete": True,
            },
        ],
    },
    {
        "name": "servers",
        "description": "List every ROB RUN server in a region, soonest wipe first",
        "options": [_region_option],
    },
    {
        "name": "next-server",
        "description": "Estimate when the next ROB RUN server opens, from past openings",
        "options": [_region_option],
    },
    {
        "name": "wipe-reminders",
        "description": "Post a reminder in a channel before servers wipe",
        "default_member_permissions": MANAGE_GUILD,
        "contexts": [0],  # servers only, not DMs
        "options": [
            {
                "type": 1,
                "name": "set",
                "description": "Turn reminders on (or change them) for this server",
                "options": [
                    {
                        "type": 7,
                        "name": "channel",
                        "description": "Channel to post reminders in",
                        "required": True,
                        "channel_types": [0, 5],  # text, announcement
                    },
                    {
                        "type": 4,
                        "name": "before",
                        "description": "How long before the wipe to post",
                        "required": True,
                        "choices": [{"name": lead_label(m), "value": m} for m in REMINDER_LEADS],
                    },
                    {
                        "type": 3,
                        "name": "region",
                        "description": "Only remind for one region (default: both)",
                        "required": False,
                        "choices": [{"name": r, "value": r} for r in REGIONS],
                    },
                ],
            },
            {"type": 1, "name": "off", "description": "Turn reminders off for this server"},
            {"type": 1, "name": "status", "description": "Show the current reminder settings"},
        ],
    },
]


def _options(data: dict) -> dict:
    return {o["name"]: o.get("value") for o in data.get("options", [])}


def _reply(content: str | None = None, *, embeds: list[dict] | None = None, ephemeral: bool = False) -> dict:
    data: dict = {"allowed_mentions": {"parse": []}}
    if content:
        data["content"] = content
    if embeds:
        data["embeds"] = embeds
    if ephemeral:
        data["flags"] = EPHEMERAL
    return {"type": CHANNEL_MESSAGE, "data": data}


def _snapshot(deps: Deps):
    s = deps.settings
    return get_snapshot(deps.store, deps.source, s.refresh_seconds, clock=deps.clock)


NO_DATA = "Server data isn't available yet. Please try again in a minute."


def handle_interaction(payload: dict, deps: Deps) -> dict:
    kind = payload.get("type")
    if kind == PING:
        return {"type": PONG}
    data = payload.get("data", {})
    if kind == AUTOCOMPLETE:
        return _autocomplete(data, deps)
    if kind == APPLICATION_COMMAND:
        name = data.get("name")
        if name == "server":
            return _server(data, deps)
        if name == "servers":
            return _servers(data, deps)
        if name == "next-server":
            return _next_server(data, deps)
        if name == "wipe-reminders":
            return _wipe_reminders(payload, data, deps)
    return _reply("Unknown command.", ephemeral=True)


def _autocomplete(data: dict, deps: Deps) -> dict:
    opts = data.get("options", [])
    focused = next((o for o in opts if o.get("focused")), None)
    region = next((o.get("value") for o in opts if o["name"] == "region"), None)
    choices = []
    snap = _snapshot(deps)
    if snap and focused and focused["name"] == "id":
        typed = str(focused.get("value", "")).strip()
        matches = [s for s in snap.in_region(region if region in REGIONS else None) if s.id.startswith(typed)]
        matches.sort(key=lambda s: (len(s.id), s.id))
        choices = [
            {"name": f"{s.id} ({s.region}, {s.population} players)", "value": s.id} for s in matches[:25]
        ]
    return {"type": AUTOCOMPLETE_RESULT, "data": {"choices": choices}}


def _server(data: dict, deps: Deps) -> dict:
    opts = _options(data)
    region, server_id = opts.get("region"), str(opts.get("id", "")).strip()
    snap = _snapshot(deps)
    if not snap:
        return _reply(NO_DATA, ephemeral=True)
    s = snap.get(region, server_id)
    if not s:
        return _reply(
            f"No {region} server with ID `{server_id}` in the latest data "
            f"(updated {ts(snap.fetched_at, 'R')}, from {SOURCE_LINK}). "
            "Check the ID on the State Selection screen, or try `/servers`.",
            ephemeral=True,
        )
    return _reply(embeds=[server_embed(s, snap, deps.now())])


def _servers(data: dict, deps: Deps) -> dict:
    region = _options(data).get("region")
    snap = _snapshot(deps)
    if not snap:
        return _reply(NO_DATA, ephemeral=True)
    return _reply(embeds=[server_list_embed(region, snap.in_region(region), snap, deps.now())])


def _next_server(data: dict, deps: Deps) -> dict:
    region = _options(data).get("region")
    snap = _snapshot(deps)  # also keeps the opening history up to date
    if not snap:
        return _reply(NO_DATA, ephemeral=True)
    now = deps.now()
    return _reply(embeds=[prediction_embed(region, predict_region(deps.store, region, now), snap, now)])


def _wipe_reminders(payload: dict, data: dict, deps: Deps) -> dict:
    guild_id = payload.get("guild_id")
    if not guild_id:
        return _reply("Wipe reminders can only be set up in a server.", ephemeral=True)
    sub = data["options"][0]
    name, opts = sub["name"], _options(sub)

    if name == "set":
        channel_id, lead, region = opts["channel"], int(opts["before"]), opts.get("region")
        where = region or " and ".join(REGIONS)
        try:
            deps.discord.post_message(
                channel_id,
                embeds=[
                    {
                        "color": COLOR,
                        "description": (
                            f"⏰ Wipe reminders for **{where}** servers will be posted here "
                            f"**{lead_label(lead)}** before each wipe.\n\n"
                            f"Data: {SOURCE_LINK}"
                        ),
                    }
                ],
            )
        except DiscordError as e:
            log.warning("can't post in channel %s: %s", channel_id, e)
            return _reply(
                f"I couldn't post in <#{channel_id}>. Make sure I can view the channel, "
                "send messages and embed links there, then try again.",
                ephemeral=True,
            )
        deps.store.hset(
            REMINDERS_KEY,
            guild_id,
            json.dumps({"channel_id": channel_id, "lead_minutes": lead, "region": region}),
        )
        return _reply(
            f"Wipe reminders are on: <#{channel_id}>, {lead_label(lead)} before each "
            f"{where} wipe. Reminders are checked every 15 minutes, so they can arrive up to "
            "about 30 minutes late. Each one shows the exact wipe time.",
            ephemeral=True,
        )

    if name == "off":
        deps.store.hdel(REMINDERS_KEY, guild_id)
        return _reply("Wipe reminders are off for this server.", ephemeral=True)

    raw = deps.store.hget(REMINDERS_KEY, guild_id)
    if not raw:
        return _reply("Wipe reminders are off. Turn them on with `/wipe-reminders set`.", ephemeral=True)
    cfg = json.loads(raw)
    return _reply(
        f"Wipe reminders go to <#{cfg['channel_id']}>, {lead_label(cfg['lead_minutes'])} "
        f"before each {cfg.get('region') or ' and '.join(REGIONS)} wipe.",
        ephemeral=True,
    )
