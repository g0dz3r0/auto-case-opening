import time
from datetime import datetime, timezone

import requests
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.tl.functions.messages import ImportChatInviteRequest

# HARD RULE: never call a sell/cashback/contract-execute endpoint on a won
# prize - only ever collect/keep it. Do not add that kind of call here.

# Epic Gift runs on a different backend than Gorilla/Frog Case (task-v2 API,
# "tma <initData>" auth header instead of "launch-params").
API_BASE = "https://api.epicgift.app"
BOT_USERNAME = "epic_gift_bot"

TASK_MIN_WAIT_SECONDS = 8

# If the daily box's cooldown has less than this left when we check, wait it
# out instead of giving up for the day. Generous because the exact unlock
# moment drifts a bit each time the box is claimed, and the scheduled run
# time doesn't move with it.
COOLDOWN_WAIT_THRESHOLD_SECONDS = 900


def call_api(init_data: str, method: str, path: str, payload: dict | None = None) -> dict:
    resp = requests.request(
        method,
        API_BASE + path,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"tma {init_data}",
        },
        json=payload,
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()


def claim_daily_giftbox(init_data: str, log) -> str | None:
    boxes = call_api(init_data, "GET", "/giftbox/available").get("giftBoxes", [])
    daily = next((b for b in boxes if b.get("type") == "daily"), None)
    if daily is None:
        log.warning("Epic Gift: no daily giftbox found in /giftbox/available")
        return None

    avail = call_api(init_data, "GET", f"/giftbox/{daily['id']}/daily-availability")
    if not avail.get("available"):
        next_at = avail.get("nextAvailableAt")
        remaining = None
        if next_at:
            next_dt = datetime.fromisoformat(next_at.replace("Z", "+00:00"))
            remaining = (next_dt - datetime.now(timezone.utc)).total_seconds()
        if remaining is not None and remaining <= COOLDOWN_WAIT_THRESHOLD_SECONDS:
            log.info("Epic Gift: daily box on cooldown for %ds, waiting it out", remaining)
            time.sleep(max(remaining, 0) + 1)
        else:
            log.info("Epic Gift: daily box not available yet (next at %s)", next_at)
            return None

    result = call_api(init_data, "POST", f"/giftbox/{daily['id']}/unbox-daily")
    log.info("Epic Gift: daily box opened, result: %s", result)

    gift = result.get("gift") or {}
    outcome = result.get("outcome")
    if outcome and outcome != "balance":
        # Only ever seen "balance" outcomes (auto-credited, nothing to claim).
        # A real NFT-type outcome would need its own claim step - flag it
        # loudly instead of guessing at one, and never touch a sell endpoint.
        log.warning("Epic Gift: non-balance outcome '%s' - check the app manually, nothing sold: %s", outcome, result)
    return gift.get("name") or outcome


def _join_link(client, link: str, log) -> None:
    tail = link.rstrip("/").rsplit("t.me/", 1)[-1]
    try:
        if tail.startswith("+") or tail.startswith("joinchat/"):
            invite_hash = tail.lstrip("+").split("joinchat/")[-1]
            client(ImportChatInviteRequest(invite_hash))
        else:
            client(JoinChannelRequest(tail.lstrip("@")))
        log.info("Epic Gift: joined %s", link)
    except Exception as e:
        log.info("Epic Gift: join attempt for %s: %s", link, e)


def run_tasks(client, init_data: str, share_target: str | None, log) -> None:
    data = call_api(init_data, "GET", "/task-v2/all")

    pending_joins: list[int] = []
    for task in data.get("tasks", []):
        if task.get("claimed") or task.get("unavailable"):
            continue
        category = task.get("category")
        task_id = task.get("id")
        try:
            if category == "join_channel":
                link = task.get("link") or task.get("url") or task.get("channelUrl")
                if link:
                    _join_link(client, link, log)
                pending_joins.append(task_id)
                continue

            elif category in ("share_referral", "share_story"):
                if not share_target:
                    log.info("Epic Gift: skipping share task %s, no SHARE_TARGET configured", task_id)
                    continue
                link = task.get("url")
                if not link:
                    invite = call_api(init_data, "POST", "/user/prepare-invite")
                    invite_id = invite.get("id")
                    link = f"https://t.me/{BOT_USERNAME}?start={invite_id}" if invite_id else None
                if link:
                    try:
                        client.send_message(share_target, link)
                    except Exception:
                        log.info("Epic Gift: could not resolve SHARE_TARGET %s, falling back to Saved Messages", share_target)
                        client.send_message("me", link)
                call_api(init_data, "POST", f"/task-v2/{task_id}/share-complete")
                log.info("Epic Gift: share task %s marked complete", task_id)

            else:
                log.info("Epic Gift: skipping unsupported task category %s (id=%s)", category, task_id)
        except Exception:
            log.exception("Epic Gift: task %s failed", task_id)

    if pending_joins:
        time.sleep(TASK_MIN_WAIT_SECONDS)
        for task_id in pending_joins:
            try:
                result = call_api(init_data, "POST", f"/task-v2/{task_id}/verify")
                log.info("Epic Gift: join task %s result: %s", task_id, result)
            except Exception:
                log.exception("Epic Gift: join task %s failed to verify", task_id)
