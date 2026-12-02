import random
import time
import uuid
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from telethon import functions
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.tl.functions.messages import ImportChatInviteRequest

# HARD RULE: never call a sell/cashback/exchange endpoint (e.g. /inventory/sell)
# on a won prize. Any code path that ends up holding a prize must only ever
# check conditions and withdraw/keep it - selling a won NFT gift is explicitly
# forbidden by the account owner, no exceptions.

# Frontend enforces a short "you must have had the link open for at least
# N seconds" delay before /tasks/check is accepted. Sleeping longer than the
# largest observed threshold (6s) avoids ERROR_TASK_NOT_COMPLETED.
TASK_MIN_WAIT_SECONDS = 8

# If the daily case's cooldown has less than this left when we check, wait it
# out instead of giving up for the day (see claim_daily_case). Generous
# because the exact unlock moment drifts a bit each time the case is claimed
# (network/API latency), and the scheduled run time doesn't move with it.
COOLDOWN_WAIT_THRESHOLD_SECONDS = 900

_FINGERPRINT_DIR = Path(__file__).parent


def get_fingerprint(account_key: str) -> str:
    # The real frontend sends a FingerprintJS visitorId as {"fingerprint": ...}
    # in /init; the backend 500s if it's missing entirely. It isn't
    # cryptographically checked, so any stable per-install string works - but
    # it MUST be distinct per account, or every twink looks like the same
    # device to Gorilla/Frog's anti-fraud, which defeats the point of running
    # separate accounts and is a ban-risk red flag on its own.
    path = _FINGERPRINT_DIR / f"fingerprint_{account_key}.txt"
    if path.exists():
        return path.read_text().strip()
    fingerprint = uuid.uuid4().hex
    path.write_text(fingerprint)
    return fingerprint


def get_init_data(client, bot_username: str, start_param: str | None = None) -> str:
    bot = client.get_entity(bot_username)
    result = client(functions.messages.RequestMainWebViewRequest(
        peer=bot,
        bot=bot,
        platform="android",
        start_param=start_param or None,
    ))
    fragment = urlparse(result.url).fragment
    # Extract the raw tgWebAppData value by hand and percent-decode it exactly
    # once (standard unquote, not the '+'-as-space unquote_plus that parse_qs
    # uses) - this is what Telegram.WebApp.initData contains in the real app.
    # A second decode pass corrupts the still-encoded "user" JSON inside it.
    raw_value = fragment.split("tgWebAppData=", 1)[1].split("&", 1)[0]
    return unquote(raw_value)


def call_api(api_base: str, init_data: str, path: str, payload: dict | None = None) -> dict:
    resp = requests.post(
        api_base + path,
        headers={
            "Content-Type": "application/json",
            "launch-params": init_data,
        },
        json=payload or {},
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") != "ok":
        raise RuntimeError(f"API error on {path}: {data}")
    return data["payload"]


def _describe_prize(prize: dict | None) -> str:
    if not prize:
        return "unknown prize"
    name = (prize.get("telegram_unique_gift_friendly_name")
            or prize.get("name")
            or prize.get("type", "prize"))
    stars = (prize.get("costs") or {}).get("stars")
    if not stars:
        return str(name)
    stars_text = f"{round(stars, 2):g}"
    return f"{name} (~{stars_text}⭐)"


def _claim_prize(api_base: str, init_data: str, inventory_id: str, log) -> None:
    # Keep the prize - NEVER call /inventory/sell here.
    try:
        conditions = call_api(api_base, init_data, "/inventory/checkConditions", {"uid": inventory_id})
    except Exception:
        log.exception("Could not check withdraw conditions for prize %s", inventory_id)
        return
    if not conditions.get("ok", True):
        log.info("Prize %s can't be withdrawn yet: %s", inventory_id, conditions)
        return
    try:
        result = call_api(api_base, init_data, "/inventory/withdraw", {"uid": inventory_id})
        log.info("Prize %s claimed and kept: %s", inventory_id, result)
    except Exception:
        # Withdrawal can require a stars fee (paid from the account's own
        # existing balance) - if that fails, leave the prize sitting in the
        # inventory rather than doing anything else with it.
        log.exception("Could not withdraw/keep prize %s (left in inventory, not sold)", inventory_id)


def claim_daily_case(api_base: str, init_data: str, fingerprint: str, log) -> str | None:
    try:
        call_api(api_base, init_data, "/init", {"fingerprint": fingerprint})
    except Exception as e:
        # Some deployments 500 on /init for reasons unrelated to auth (seen on
        # Frog Case); the rest of the API still works fine without it.
        log.warning("/init failed, continuing anyway: %s", e)

    games = call_api(api_base, init_data, "/games/get")["items"]
    daily_case = next((g for g in games if g.get("freeCategory") == "daily"), None)
    if daily_case is None:
        log.warning("No case with freeCategory=daily found in /games/get response")
        return None

    now = int(time.time())
    block_to = daily_case.get("blockTo")
    if block_to and block_to > now:
        remaining = block_to - now
        if remaining <= COOLDOWN_WAIT_THRESHOLD_SECONDS:
            # The scheduled run landed a few seconds before the exact 24h
            # mark (yesterday's claim time drifts slightly run to run) -
            # wait it out instead of skipping the whole day, which would
            # otherwise keep missing by the same margin forever.
            log.info("Daily case on cooldown for %ds, waiting it out", remaining)
            time.sleep(remaining + 1)
        else:
            log.info("Daily case on cooldown for another %.1fh", remaining / 3600)
            return None

    result = call_api(api_base, init_data, "/games/roulette/spin", {
        "caseUid": daily_case["uid"],
        "currency": "none",
        "demo": False,
    })
    log.info("Daily case opened, result: %s", result)

    prize = next((p for p in daily_case.get("prizes", []) if p.get("uid") == result.get("prizeId")), None)
    description = _describe_prize(prize)

    inventory_id = result.get("inventoryId")
    if inventory_id:
        _claim_prize(api_base, init_data, inventory_id, log)

    return description


def _join_link(client, link: str, log) -> None:
    tail = link.rstrip("/").rsplit("t.me/", 1)[-1]
    try:
        if tail.startswith("+") or tail.startswith("joinchat/"):
            invite_hash = tail.lstrip("+").split("joinchat/")[-1]
            client(ImportChatInviteRequest(invite_hash))
        else:
            client(JoinChannelRequest(tail.lstrip("@")))
        log.info("Joined %s", link)
    except Exception as e:
        # Already a member, or a public group that doesn't need joining to
        # read - either way /tasks/check will decide if the task is really done.
        log.info("Join attempt for %s: %s", link, e)


def _start_link_task(client, task: dict, log) -> None:
    link = task.get("link")
    if link and "t.me/" in link:
        _join_link(client, link, log)


def _start_share_task(client, bot_username: str, api_base: str, init_data: str,
                       task: dict, share_target: str, log) -> None:
    # getShareMessage needs {"type": <key>[, "payload": <extra>]}. The generic
    # daily share task hardcodes type="default" on the frontend - it isn't
    # part of the task object we get back from /tasks/get.
    body = {"type": task.get("shareType") or "default"}
    if task.get("payload"):
        body["payload"] = task["payload"]
    share = call_api(api_base, init_data, "/user/getShareMessage", body)
    msg_id = share["id"]

    bot = client.get_entity(bot_username)
    prepared = client(functions.messages.GetPreparedInlineMessageRequest(bot=bot, id=msg_id))

    try:
        target = client.get_entity(share_target)
    except Exception:
        # This account may not be a member of a SHARE_TARGET chat only the
        # main account has seen before (a bare id needs a cached entity) -
        # Saved Messages always works and still satisfies the task.
        log.info("Could not resolve SHARE_TARGET %s, falling back to Saved Messages", share_target)
        target = client.get_entity("me")
    client(functions.messages.SendInlineBotResultRequest(
        peer=target,
        query_id=prepared.query_id,
        id=prepared.result.id,
        random_id=random.getrandbits(63),
    ))
    log.info("Sent prepared share message %s to %s", msg_id, share_target)


def _check_task(api_base: str, init_data: str, task: dict, log) -> None:
    result = call_api(api_base, init_data, "/tasks/check", {
        "id": task["id"],
        "category": task.get("category"),
    })
    log.info("Task %s check result: %s", task.get("id"), result)


NOT_AUTOMATABLE_TIDS = {
    "share-story": "requires posting a native Telegram Story, not scriptable via bot API",
    "home-screen": "client-side PWA install prompt, nothing to call server-side",
}


def _iter_tasks(payload):
    tasks_obj = payload.get("tasks", payload if isinstance(payload, list) else {})
    if isinstance(tasks_obj, list):
        yield from tasks_obj
        return
    if isinstance(tasks_obj, dict):
        for group in tasks_obj.values():
            if isinstance(group, list):
                yield from group


def run_pending_tasks(client, bot_username: str, api_base: str, init_data: str,
                       share_target: str | None, log) -> None:
    payload = call_api(api_base, init_data, "/tasks/get")
    tasks = list(_iter_tasks(payload))
    if not tasks and payload.get("tasks"):
        log.warning("Unexpected /tasks/get response shape: %r", payload)

    # Two phases instead of start-wait-check per task one at a time: fire off
    # every task's action first, sleep the anti-bot minimum ONCE, then check
    # them all - turns N*8s of sequential waiting into a single 8s wait.
    pending: list[dict] = []
    for task in tasks:
        if task.get("active") == 0 or task.get("completed"):
            continue
        task_id = task.get("id")
        tid = task.get("tid")
        try:
            if task.get("link"):
                _start_link_task(client, task, log)
                pending.append(task)
            elif tid == "share-message":
                if not share_target:
                    log.info("Skipping share task %s: no SHARE_TARGET configured", task_id)
                    continue
                _start_share_task(client, bot_username, api_base, init_data, task, share_target, log)
                pending.append(task)
            elif tid in NOT_AUTOMATABLE_TIDS:
                log.info("Skipping task %s (%s): %s", task_id, tid, NOT_AUTOMATABLE_TIDS[tid])
            else:
                log.info("Skipping unrecognized task %s (category=%s, tid=%s)", task_id, task.get("category"), tid)
        except Exception:
            log.exception("Task %s failed to start", task_id)

    if not pending:
        return
    time.sleep(TASK_MIN_WAIT_SECONDS)
    for task in pending:
        try:
            _check_task(api_base, init_data, task, log)
        except Exception:
            log.exception("Task %s failed to check", task.get("id"))
