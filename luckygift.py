"""Lucky Gift (@luckygift_app) - free 24h case + daily task rewards."""
import uuid

import requests
from telethon import functions
from telethon.tl.functions.channels import JoinChannelRequest

# HARD RULE: never call /api/gifts/{id}/sell or /withdraw - prizes are only kept.

API_BASE = "https://app.xcase.dev"
BOT_USERNAME = "luckygift_app"
DAILY_CASE_ID = 1  # "free-24h"


def _call(token: str | None, method: str, path: str, body=None) -> dict:
    headers = {"Idempotency-Key": uuid.uuid4().hex}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = requests.request(method, API_BASE + path, headers=headers, json=body, timeout=20)
    if resp.status_code >= 400:
        raise RuntimeError(f"{method} {path} -> {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def login(init_data: str) -> str:
    return _call(None, "POST", "/api/auth/telegram", {"init_data": init_data})["token"]


def _describe_item(item: dict | None) -> str:
    if not item:
        return "unknown prize"
    if item.get("kind") == "balance":
        return f"{int(item.get('amount_nano', 0)) / 1e9:g} TON"
    name = item.get("collection") or item.get("title") or item.get("kind") or "prize"
    price = item.get("price_nano")
    return f"{name} (~{int(price) / 1e9:.2f} TON)" if price else str(name)


def claim_daily_case(client, init_data: str, log) -> str | None:
    token = login(init_data)
    info = _call(token, "GET", f"/api/cases/{DAILY_CASE_ID}")

    channel = info.get("channel_username")
    if channel:
        try:
            client(JoinChannelRequest(channel))
        except Exception as e:
            log.info("LuckyGift: join %s: %s", channel, e)
    try:  # the daily case requires the bot to be allowed to message the user
        client(functions.bots.AllowSendMessageRequest(bot=client.get_entity(BOT_USERNAME)))
    except Exception as e:
        log.info("LuckyGift: allow-write: %s", e)

    description = None
    try:
        result = _call(token, "POST", f"/api/cases/{DAILY_CASE_ID}/open", {})
        log.info("LuckyGift: daily case opened: %s", result)
        description = _describe_item(result.get("item"))
    except RuntimeError as e:
        log.info("LuckyGift: daily case not opened (cooldown?): %s", e)

    claim_tasks(token, log)
    return description


def claim_tasks(token: str, log) -> None:
    try:
        tasks = _call(token, "GET", "/api/rewards/tasks").get("tasks", [])
    except Exception:
        log.exception("LuckyGift: could not list tasks")
        return
    for task in tasks:
        if task.get("claimable") and not task.get("claimed"):
            try:
                _call(token, "POST", f"/api/rewards/tasks/{task['id']}/claim", {})
                log.info("LuckyGift: claimed task %s", task["id"])
            except Exception as e:
                log.info("LuckyGift: claim %s failed: %s", task["id"], e)
