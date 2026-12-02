"""BattleBalls (@Battleballsbot / battleton.ru) - free daily case over socket.io."""
import time
from urllib.parse import unquote, urlparse

import socketio
from telethon import functions
from telethon.tl.functions.channels import JoinChannelRequest

# HARD RULE: never emit sellGifts / withdraw* - prizes are only kept.

BOT_USERNAME = "Battleballsbot"
SITE = "https://battleton.ru"


def get_init_data(client) -> str:
    bot = client.get_entity(BOT_USERNAME)
    # Bot has no main mini app; the "Играть" inline button opens SITE.
    result = client(functions.messages.RequestWebViewRequest(
        peer=bot, bot=bot, platform="android", url=SITE + "/", from_bot_menu=False))
    raw = urlparse(result.url).fragment.split("tgWebAppData=", 1)[1].split("&", 1)[0]
    return unquote(raw)


def _ensure_started(client, ref: str | None, log) -> None:
    """Send /start (with the referral payload) the first time only."""
    bot = client.get_entity(BOT_USERNAME)
    if client.get_messages(bot, limit=1).total:
        return
    client.send_message(bot, f"/start {ref}" if ref else "/start")
    log.info("BattleBalls: started bot%s", f" with ref {ref}" if ref else "")
    time.sleep(3)


def _describe(res: dict) -> str:
    prize = res.get("prize") or res.get("win") or {}
    if isinstance(prize, dict):
        if prize.get("name"):
            return f"{prize['name']} (~{prize.get('price', 0):g} TON)" if prize.get("price") else prize["name"]
        if prize.get("ton"):
            return f"{prize['ton']:g} TON"
    return str(prize or res.get("proof", {}).get("prize") or "prize")


def claim_free_case(client, log, ref: str | None = None) -> str | None:
    _ensure_started(client, ref, log)
    init_data = get_init_data(client)

    sio = socketio.Client()
    sio.connect(SITE, auth={"initData": init_data}, transports=["websocket"])
    try:
        sio.emit("auth", {"page": "index"})
        time.sleep(1)
        state = sio.call("freeCase", {}, timeout=15)
        if state.get("error") or not state.get("box"):
            log.info("BattleBalls: free case unavailable: %s", state.get("error"))
            return None

        for ch in state.get("channels") or []:
            if ch.get("ok") is not True:
                try:
                    client(JoinChannelRequest(ch["id"].lstrip("@")))
                    log.info("BattleBalls: joined %s", ch["id"])
                except Exception as e:
                    log.info("BattleBalls: join %s: %s", ch["id"], e)
        time.sleep(2)
        state = sio.call("freeCase", {"check": True}, timeout=15)

        if not state.get("ready") or state.get("hold"):
            log.info("BattleBalls: free case not ready (nextAt=%s hold=%s)", state.get("nextAt"), state.get("hold"))
            return None

        res = sio.call("freeCaseOpen", {"hash": state["hash"], "fast": True}, timeout=20)
        if res.get("error"):
            log.info("BattleBalls: open failed: %s", res["error"])
            return None
        log.info("BattleBalls: free case opened: %s", res)
        return _describe(res)
    finally:
        sio.disconnect()
