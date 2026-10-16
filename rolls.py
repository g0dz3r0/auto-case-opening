import time
import uuid
from datetime import datetime, timezone

import requests
from telethon.tl.functions.channels import JoinChannelRequest

# HARD RULE: never resolve a won prize with SELL (or ADD_TO_PVP) - only CLAIM
# it. Selling a won gift is forbidden by the account owner, no exceptions.

API_BASE = "https://app.rolls.codes/api"
BOT_USERNAME = "rollsgame_bot"
FREE_CASE_ID = "free"

# Wait out a cooldown that has less than this left instead of skipping the day
# (same reasoning as the other apps: the unlock moment drifts vs. the schedule).
COOLDOWN_WAIT_THRESHOLD_SECONDS = 900


def call_api(init_data: str, method: str, path: str, *, params=None, body=None) -> dict:
    resp = requests.request(
        method,
        API_BASE + path,
        headers={
            "Authorization": init_data,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Idempotency-Key": uuid.uuid4().hex,
        },
        params=params,
        json=body,
        timeout=20,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"{method} {path} -> {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def _join_channels(client, usernames: list[str], log) -> None:
    for username in usernames:
        try:
            client(JoinChannelRequest(username.lstrip("@")))
            log.info("Rolls: joined %s", username)
        except Exception as e:
            log.info("Rolls: join attempt for %s: %s", username, e)


def _seconds_until(iso: str | None) -> float:
    if not iso:
        return 0.0
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (dt - datetime.now(timezone.utc)).total_seconds()


def _describe_prize(prize: dict | None) -> str:
    if not prize:
        return "unknown prize"
    name = prize.get("name") or prize.get("title") or prize.get("type") or "prize"
    ton = prize.get("amount_ton")
    if prize.get("type") != "TON" and isinstance(ton, (int, float)) and ton:
        return f"{name} (~{ton:g} TON)"
    return str(name)


def claim_free_case(client, init_data: str, log) -> str | None:
    items = call_api(init_data, "GET", "/v1/cases/list").get("items", [])
    case = next((c for c in items if c.get("case_id") == FREE_CASE_ID), None)
    if case is None:
        log.warning("Rolls: free case not found in /v1/cases/list")
        return None

    remaining = _seconds_until(case.get("next_open_at"))
    if remaining > 0:
        if remaining <= COOLDOWN_WAIT_THRESHOLD_SECONDS:
            log.info("Rolls: free case on cooldown for %ds, waiting it out", remaining)
            time.sleep(remaining + 1)
        else:
            log.info("Rolls: free case on cooldown for another %.1fh", remaining / 3600)
            return None

    _join_channels(client, case.get("required_channels") or [], log)

    result = call_api(init_data, "POST", "/v1/cases/open", body={
        "case_id": FREE_CASE_ID,
        "payment_method": "TON",
        "is_paid": True,
    })
    log.info("Rolls: free case opened, result: %s", result)

    spin = result.get("result") or {}
    prize = spin.get("prize")
    description = _describe_prize(prize)

    if spin.get("needs_resolution") and spin.get("spin_id"):
        # Keep the prize - CLAIM only, NEVER SELL.
        try:
            resolved = call_api(init_data, "POST", "/v1/spin-rolls/reward/resolve",
                                body={"spin_id": spin["spin_id"], "action": "CLAIM"})
            log.info("Rolls: prize claimed and kept: %s", resolved)
        except Exception:
            log.exception("Rolls: could not CLAIM prize %s (left unresolved, not sold)", spin.get("spin_id"))

    return description
