# figgleBOTtom: ROB RUN server bot

A free, non-monetised Discord bot for the ROB RUN community. It shows live data about the
game's **EU-0** and **US-0** servers: population, uptime and an exact countdown to each
server's wipe. Server data comes from **[robruntracker.com](https://robruntracker.com)**.

## Commands

| Command | What it does |
|---|---|
| `/server region:US-0 id:1234` | Population, uptime and wipe countdown for one server. The ID autocompletes. |
| `/servers region:EU-0` | Every server in a region, soonest wipe first |
| `/next-server region:US-0` | Estimate when the next server opens, from past openings |
| `/wipe-reminders set channel before [region]` | Post a reminder in a channel before servers wipe (needs Manage Server) |
| `/wipe-reminders off` / `status` | Turn reminders off, or show the current settings |

Times use Discord timestamps, so each reader sees their own timezone and the countdowns update live.

### Next-server estimate (shown in the bot's nickname)

Every fetch logs each server's real opening time in Redis (60 days kept). Openings within 10
minutes of each other count as one event. The estimate is the last opening plus the median of
the last 20 gaps, with the middle half of the gaps as the likely range. It needs 3+ openings per
region, and confidence goes from low to high as history grows. See `robrunbot/prediction.py`.

Every 15 minutes the bot sets its nickname in each server it's in, e.g.
`Next EU 18:40 · US 21:15 UTC` (`MOCK …` on mock data, `now` when overdue, `?` without enough
history). It's a nickname rather than a rich presence because a presence needs an always-on
gateway connection, which Vercel's free plan can't keep open. Set `NICK_TIMEZONE` to change the
timezone. The API is only called when the text changes.

A nickname can't hold a link, so `scripts/register_commands.py` also sets the bot's **About Me**
to credit robruntracker.com with a link. Check with robruntracker.com that this covers the
nickname under their terms.

## Data source terms (robruntracker.com community tier)

- **Non-monetised only.** No ads, shop, donations-for-perks or paid features. Any of those
  needs a commercial license agreed with robruntracker.com first.
- **Attribution everywhere.** Every place the numbers appear names robruntracker.com with a
  working link. All embeds go through `robrunbot/attribution.py`, and
  `tests/test_core.py::test_every_embed_builder_attributes_source` fails if one doesn't.
- **Polite fetching.** Data is fetched at most once per `REFRESH_MINUTES` (default 5), shared
  across all users and servers. Commands never trigger extra fetches.

**Status:** access is pending, so the bot runs on mock data (`DATA_SOURCE=mock`), and every
embed is labelled "Mock data, not live". See [notes/robruntracker-api.md](notes/robruntracker-api.md).

## How it runs (Vercel)

Vercel runs code per request, so instead of keeping a gateway connection open, the bot uses
Discord's **HTTP interactions**: Discord sends each slash command to a Vercel Function.

```
Discord ──POST /api/interactions──▶ app.py (FastAPI) ──▶ robrunbot/commands.py
                                                │
Vercel Schedule (every 15 min) ──GET /api/tick──┤──▶ reminders.py + nickname.py ──▶ Discord REST
                                                ▼
                         robrunbot/cache.py ◀──▶ Upstash Redis (snapshot, lock, reminder settings)
                                │ at most once per REFRESH_MINUTES
                                ▼
                         robrunbot/sources/  (mock.py now, robruntracker.py later)
```

- The bot appears **offline** in the member list (no gateway connection). Commands still work.
- Hobby schedules run at most every 15 minutes, with up to 15 minutes of jitter, so a reminder
  can arrive up to about 30 minutes after its lead time. Each one shows the exact wipe time.
- Everything fits Vercel's free Hobby plan plus Upstash's free tier.

## Setup

### 1. Discord application
1. [Discord Developer Portal](https://discord.com/developers/applications) → New Application.
2. **General Information**: copy the *Application ID* and *Public Key*.
3. **Bot**: Reset Token and copy it. No privileged intents are needed.
4. Invite the bot (replace `APP_ID`):
   `https://discord.com/oauth2/authorize?client_id=APP_ID&scope=bot+applications.commands&permissions=67128320`
   (View Channels, Send Messages, Embed Links for reminders; Change Nickname for the estimate.)

### 2. Vercel
1. Import this GitHub repo as a Vercel project (it detects FastAPI from `app.py`).
2. **Storage / Marketplace → Upstash → Redis** (free) and connect it to the project. This sets
   `KV_REST_API_URL` and `KV_REST_API_TOKEN`.
3. **Settings → Environment Variables**: add `DISCORD_APPLICATION_ID`, `DISCORD_PUBLIC_KEY`,
   `DISCORD_TOKEN`, `CRON_SECRET` (random, 16+ chars) and `DATA_SOURCE=mock`. See `.env.example`.
4. Deploy to production.
5. Back in the Developer Portal → **General Information → Interactions Endpoint URL**:
   `https://<your-project>.vercel.app/api/interactions` → Save. Discord sends a test request,
   and the save only succeeds if the deployment answers it.

### 3. Register the slash commands
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env.local   # fill in DISCORD_TOKEN, DISCORD_APPLICATION_ID, DISCORD_GUILD_ID
.venv/bin/python scripts/register_commands.py           # your test server, appears instantly
.venv/bin/python scripts/register_commands.py --global  # every server, once you're happy
```
Run it again whenever the command definitions in `robrunbot/commands.py` change. It also sets
the bot's About Me (with the robruntracker.com credit).

## Development

```bash
.venv/bin/python -m pytest          # tests
.venv/bin/uvicorn app:app --reload --env-file .env.local   # local server on :8000
```
Without `KV_REST_API_*` set, storage is in memory. To try commands from Discord against a
local server, expose it with a tunnel and point the Interactions Endpoint URL at it.

### Switching to the real data
1. Put the endpoint, auth and response format in `notes/robruntracker-api.md`.
2. Implement `fetch_servers()` in `robrunbot/sources/robruntracker.py`, mapping each entry to a
   `ServerRecord` (`robrunbot/records.py`).
3. Set `DATA_SOURCE=robruntracker` plus `ROBRUNTRACKER_API_URL` / `ROBRUNTRACKER_API_KEY` in Vercel and redeploy.

## Layout

```
app.py                     Vercel entrypoint (FastAPI): /api/interactions, /api/tick
robrunbot/attribution.py   robruntracker.com credit added to every embed
robrunbot/cache.py         shared snapshot + once-per-interval fetch lock
robrunbot/commands.py      slash command definitions and handlers
robrunbot/reminders.py     15-minute tick: wipe reminders + nickname
robrunbot/prediction.py    opening history + next-server estimate
robrunbot/nickname.py      estimate shown as the bot's nickname
robrunbot/sources/         data sources (mock, robruntracker)
robrunbot/store.py         Upstash Redis REST client / in-memory store
data/mock-servers.json     mock servers for development
scripts/register_commands.py
vercel.json                15-minute reminder schedule
notes/                     data access notes
```

Secrets live in `.env.local` (local) and Vercel's environment variables. All `.env*` files
except `.env.example` are git-ignored.
