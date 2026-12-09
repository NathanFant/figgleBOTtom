"""Discord embeds. Every builder here shows server numbers, so every one attributes the source."""
from __future__ import annotations

from .attribution import with_attribution
from .cache import Snapshot
from .prediction import Prediction
from .records import ServerRecord

COLOR = 0xE8743B
MAX_LIST_LINES = 25


def format_duration(seconds: int) -> str:
    """3d 4h 12m. Minutes only under an hour; never negative."""
    seconds = max(0, int(seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    parts = []
    if days:
        parts.append(f"{days}d")
    if days or hours:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def lead_label(minutes: int) -> str:
    """30 -> '30 minutes', 60 -> '1 hour', 360 -> '6 hours'."""
    if minutes % 60:
        return f"{minutes} minutes"
    h = minutes // 60
    return "1 hour" if h == 1 else f"{h} hours"


def ts(unix: int, style: str = "f") -> str:
    """Discord timestamp: shown in each reader's own timezone, and `R` counts down live."""
    return f"<t:{int(unix)}:{style}>"


def _wipe_text(s: ServerRecord, now: int) -> str:
    if s.wipe_at <= now:
        return f"Wipe was due {ts(s.wipe_at, 'R')}. Waiting for fresh data."
    return f"in **{format_duration(s.wipe_at - now)}**\n{ts(s.wipe_at)} ({ts(s.wipe_at, 'R')})"


def server_embed(s: ServerRecord, snap: Snapshot, now: int) -> dict:
    embed = {
        "title": f"ROB RUN {s.region} · Server {s.id}",
        "color": COLOR,
        "fields": [
            {"name": "Population", "value": f"**{s.population}** players", "inline": True},
            {
                "name": "Uptime",
                "value": f"**{format_duration(now - s.opened_at)}**\nopened {ts(s.opened_at)}",
                "inline": True,
            },
            {"name": "Wipe", "value": _wipe_text(s, now), "inline": False},
        ],
    }
    return with_attribution(embed, fetched_at=snap.fetched_at, is_mock=snap.is_mock)


def server_list_embed(region: str, servers: list[ServerRecord], snap: Snapshot, now: int) -> dict:
    servers = sorted(servers, key=lambda s: s.wipe_at)
    lines = [
        f"**{s.id}** · {s.population} players · up {format_duration(now - s.opened_at)} · "
        f"wipes {ts(s.wipe_at, 'R')}"
        for s in servers[:MAX_LIST_LINES]
    ]
    if len(servers) > MAX_LIST_LINES:
        lines.append(f"…and {len(servers) - MAX_LIST_LINES} more. Use `/server` for one server.")
    embed = {
        "title": f"ROB RUN {region} servers ({len(servers)})",
        "color": COLOR,
        "description": "\n".join(lines) if lines else "No servers listed right now.",
    }
    return with_attribution(embed, fetched_at=snap.fetched_at, is_mock=snap.is_mock)


def reminder_embed(servers: list[ServerRecord], snap: Snapshot, now: int) -> dict:
    servers = sorted(servers, key=lambda s: s.wipe_at)
    lines = [
        f"**{s.region} · {s.id}** wipes {ts(s.wipe_at, 'R')} ({ts(s.wipe_at, 't')}) · "
        f"{s.population} players"
        for s in servers[:MAX_LIST_LINES]
    ]
    if len(servers) > MAX_LIST_LINES:
        lines.append(f"…and {len(servers) - MAX_LIST_LINES} more.")
    embed = {
        "title": "⏰ Wipe reminder" if len(servers) == 1 else f"⏰ {len(servers)} servers wiping soon",
        "color": COLOR,
        "description": "\n".join(lines),
    }
    return with_attribution(embed, fetched_at=snap.fetched_at, is_mock=snap.is_mock)


def prediction_embed(region: str, p: Prediction | None, snap: Snapshot, now: int) -> dict:
    if p is None:
        desc = (
            "Not enough history yet. The bot logs every server opening it sees and needs at "
            "least three separate openings in this region to estimate the next one."
        )
        fields = []
    else:
        if p.overdue:
            when = f"**Any time now**. Expected {ts(p.expected_at, 'R')}, no new server seen yet."
        else:
            when = f"**{ts(p.expected_at, 'R')}** ({ts(p.expected_at)})"
        desc = f"{when}\nLikely between {ts(p.earliest, 't')} and {ts(p.latest, 't')}."
        fields = [
            {"name": "Last opening", "value": ts(p.last_opened_at, "R"), "inline": True},
            {"name": "Usual gap", "value": format_duration(p.typical_gap), "inline": True},
            {"name": "Confidence", "value": f"{p.confidence} ({p.samples} gaps)", "inline": True},
        ]
    embed = {
        "title": f"Next {region} server: estimate",
        "color": COLOR,
        "description": desc + "\n\n-# A guess from past openings, not an announcement.",
        "fields": fields,
    }
    return with_attribution(embed, fetched_at=snap.fetched_at, is_mock=snap.is_mock)
