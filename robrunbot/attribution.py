"""robruntracker.com community-tier terms.

Every place the numbers appear must name robruntracker.com as the source with a visible,
working link. Every embed that shows server data MUST go through with_attribution();
tests/test_attribution.py enforces this for each embed builder.
"""
from __future__ import annotations

SOURCE_NAME = "robruntracker.com"
SOURCE_URL = "https://robruntracker.com"
SOURCE_LINK = f"[{SOURCE_NAME}]({SOURCE_URL})"


def with_attribution(embed: dict, *, fetched_at: int | None = None, is_mock: bool = False) -> dict:
    """Add the source credit to an embed dict.

    Puts a clickable link in the description (Discord footers can't hold links) and the
    source name in the footer.
    """
    line = f"Data: {SOURCE_LINK}"
    if fetched_at:
        line += f" · updated <t:{int(fetched_at)}:R>"
    if is_mock:
        line = f"⚠️ **Mock data, not live.**\n{line}"

    existing = embed.get("description")
    embed["description"] = f"{existing}\n\n{line}" if existing else line
    embed["footer"] = {"text": f"Source: {SOURCE_NAME}"}
    return embed
