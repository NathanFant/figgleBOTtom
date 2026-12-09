"""Vercel entrypoint: a FastAPI app that Discord calls for every slash command.

Routes
  POST /api/interactions  Discord's Interactions Endpoint URL (signature-verified)
  GET  /api/tick          Wipe reminders. Called by the Vercel Schedule in vercel.json.
  GET  /                  Health check
"""
from __future__ import annotations

import hmac
import json
import logging

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse
from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey

from robrunbot.attribution import SOURCE_URL
from robrunbot.commands import handle_interaction
from robrunbot.deps import get_deps
from robrunbot.reminders import run_tick

logging.basicConfig(level=logging.INFO)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def verify_signature(public_key: str, signature: str, timestamp: str, body: bytes) -> bool:
    try:
        VerifyKey(bytes.fromhex(public_key)).verify(timestamp.encode() + body, bytes.fromhex(signature))
        return True
    except (BadSignatureError, ValueError):
        return False


@app.get("/")
def health():
    return PlainTextResponse(f"ROB RUN bot is running. Server data from {SOURCE_URL}\n")


@app.post("/api/interactions")
async def interactions(request: Request):
    deps = get_deps()
    body = await request.body()
    sig = request.headers.get("x-signature-ed25519", "")
    stamp = request.headers.get("x-signature-timestamp", "")
    if not deps.settings.discord_public_key or not verify_signature(
        deps.settings.discord_public_key, sig, stamp, body
    ):
        return PlainTextResponse("invalid request signature", status_code=401)
    payload = json.loads(body)
    return JSONResponse(await run_in_threadpool(handle_interaction, payload, deps))


@app.get("/api/tick")
async def tick(request: Request):
    deps = get_deps()
    secret = deps.settings.cron_secret
    auth = request.headers.get("authorization", "")
    if not secret or not hmac.compare_digest(auth, f"Bearer {secret}"):
        return PlainTextResponse("unauthorized", status_code=401)
    return JSONResponse(await run_in_threadpool(run_tick, deps))
