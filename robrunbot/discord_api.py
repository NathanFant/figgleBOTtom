"""Minimal Discord REST client: posting reminders and registering slash commands."""
from __future__ import annotations

import httpx

API_BASE = "https://discord.com/api/v10"


class DiscordError(Exception):
    def __init__(self, status: int, body: str):
        super().__init__(f"Discord API {status}: {body[:300]}")
        self.status = status


class DiscordAPI:
    def __init__(self, token: str, application_id: str, timeout: float = 5.0):
        self.application_id = application_id
        self.client = httpx.Client(
            base_url=API_BASE,
            headers={
                "Authorization": f"Bot {token}",
                "User-Agent": "DiscordBot (https://github.com/NathanFant/figgleBOTtom, 0.1)",
            },
            timeout=timeout,
        )

    def _check(self, r: httpx.Response) -> httpx.Response:
        if r.status_code >= 400:
            raise DiscordError(r.status_code, r.text)
        return r

    def post_message(self, channel_id: str, *, embeds: list[dict] | None = None, content: str | None = None) -> dict:
        body: dict = {"allowed_mentions": {"parse": []}}
        if embeds:
            body["embeds"] = embeds
        if content:
            body["content"] = content
        return self._check(self.client.post(f"/channels/{channel_id}/messages", json=body)).json()

    def list_guilds(self) -> list[dict]:
        """Servers the bot is in (first 200, plenty for a community bot)."""
        return self._check(self.client.get("/users/@me/guilds", params={"limit": 200})).json()

    def set_own_nick(self, guild_id: str, nick: str | None) -> None:
        """Set the bot's nickname in a server. None resets it to the bot's username."""
        self._check(self.client.patch(f"/guilds/{guild_id}/members/@me", json={"nick": nick}))

    def set_app_description(self, description: str) -> None:
        """The bot's About Me / profile description."""
        self._check(self.client.patch("/applications/@me", json={"description": description}))

    def put_commands(self, commands: list[dict], guild_id: str | None = None) -> list[dict]:
        path = f"/applications/{self.application_id}"
        path += f"/guilds/{guild_id}/commands" if guild_id else "/commands"
        return self._check(self.client.put(path, json=commands)).json()
