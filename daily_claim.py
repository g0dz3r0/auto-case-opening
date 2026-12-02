import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from telethon.sync import TelegramClient

import config
import battleballs
import epic_gift
import luckygift
import rolls
from apps import APPS
from common import claim_daily_case, get_fingerprint, get_init_data, run_pending_tasks

BASE_DIR = Path(__file__).parent
LOG_PATH = BASE_DIR / "daily_claim.log"

logging.basicConfig(
    filename=LOG_PATH,
    encoding="utf-8",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("case_bots")

# HARD RULE (see common.py / epic_gift.py): prizes are only ever collected,
# never sold or exchanged. Nothing in this file should call a sell endpoint.

APP_EMOJI = {
    "Gorilla Case": "\U0001F98D",  # monkey
    "Frog Case": "\U0001F438",  # frog
    "Epic Gift": "\U0001F381",  # wrapped gift
    "Rolls": "\U0001F3B2",  # game die
    "Lucky Gift": "\U0001F340",  # four leaf clover
    "BattleBalls": "\u26BD",  # ball
}


def run_app(client: TelegramClient, app: dict, wins: list[tuple[str, str]], fingerprint: str) -> None:
    log.info("=== %s ===", app["name"])
    init_data = get_init_data(client, app["bot_username"])

    try:
        prize = claim_daily_case(app["api_base"], init_data, fingerprint, log)
        if prize:
            wins.append((app["name"], prize))
    except Exception:
        log.exception("%s: failed to claim daily case", app["name"])

    try:
        run_pending_tasks(client, app["bot_username"], app["api_base"], init_data,
                           getattr(config, "SHARE_TARGET", None), log)
    except Exception:
        log.exception("%s: failed to run tasks", app["name"])


def run_rolls(client: TelegramClient, wins: list[tuple[str, str]]) -> None:
    log.info("=== Rolls ===")
    try:
        init_data = get_init_data(client, rolls.BOT_USERNAME)
        prize = rolls.claim_free_case(client, init_data, log)
        if prize:
            wins.append(("Rolls", prize))
    except Exception:
        log.exception("Rolls: failed to claim free case")


def run_luckygift(client: TelegramClient, wins: list[tuple[str, str]]) -> None:
    log.info("=== Lucky Gift ===")
    try:
        ref = getattr(config, "LUCKYGIFT_REF", None)
        init_data = get_init_data(client, luckygift.BOT_USERNAME, start_param=ref)
        prize = luckygift.claim_daily_case(client, init_data, log)
        if prize:
            wins.append(("Lucky Gift", prize))
    except Exception:
        log.exception("Lucky Gift: failed to claim daily case")


def run_battleballs(client: TelegramClient, wins: list[tuple[str, str]]) -> None:
    log.info("=== BattleBalls ===")
    try:
        prize = battleballs.claim_free_case(client, log, getattr(config, "BATTLEBALLS_REF", None))
        if prize:
            wins.append(("BattleBalls", prize))
    except Exception:
        log.exception("BattleBalls: failed to claim free case")


def run_epic_gift(client: TelegramClient, wins: list[tuple[str, str]]) -> None:
    log.info("=== Epic Gift ===")
    share_target = getattr(config, "SHARE_TARGET", None)
    try:
        init_data = get_init_data(client, epic_gift.BOT_USERNAME)
    except Exception:
        log.exception("Epic Gift: failed to get init data")
        return

    try:
        prize = epic_gift.claim_daily_giftbox(init_data, log)
        if prize:
            wins.append(("Epic Gift", prize))
    except Exception:
        log.exception("Epic Gift: failed to claim daily giftbox")

    try:
        epic_gift.run_tasks(client, init_data, share_target, log)
    except Exception:
        log.exception("Epic Gift: failed to run tasks")


def require_authorized(client: TelegramClient, account: dict) -> None:
    # client.start() would prompt for a login code on stdin for an account
    # that isn't logged in yet - in a scheduled run nobody can answer, so the
    # whole run hangs forever. Fail that one account fast instead.
    if not client.is_user_authorized():
        raise RuntimeError(
            f"{account['phone']} is not logged in (no valid session) - run login_account.py/login_qr.py for it"
        )


def run_account(account: dict) -> list[tuple[str, str, str]]:
    """Returns a list of (account_label, app_name, prize_description)."""
    # telethon.sync needs a per-thread asyncio event loop; worker threads
    # spawned by ThreadPoolExecutor don't have one by default.
    asyncio.set_event_loop(asyncio.new_event_loop())

    wins: list[tuple[str, str]] = []
    session_path = str(BASE_DIR / account["session"])
    with TelegramClient(session_path, config.API_ID, config.API_HASH) as client:
        require_authorized(client, account)
        label = account.get("label") or (client.get_me().first_name or account["phone"])
        fingerprint = get_fingerprint(account["session"])
        for app in APPS:
            run_app(client, app, wins, fingerprint)
        if not account.get("skip_epic_gift"):
            run_epic_gift(client, wins)
        run_rolls(client, wins)
        run_luckygift(client, wins)
        run_battleballs(client, wins)
    return [(label, app_name, prize) for app_name, prize in wins]


def build_summary_text(all_wins: list[tuple[str, str, str]]) -> str:
    lines = [f"\U0001F3C6 Улов за {time.strftime('%d.%m.%Y')}:"]
    for label, app_name, prize in all_wins:
        emoji = APP_EMOJI.get(app_name, "\u2728")
        lines.append(f"{emoji} {label} выбил в {app_name}: {prize}")
    return "\n".join(lines)


def post_rewards_summary(all_wins: list[tuple[str, str, str]]) -> None:
    if not all_wins:
        log.info("Nothing won this run, skipping rewards channel post")
        return

    text = build_summary_text(all_wins)

    reporter = config.ACCOUNTS[0]
    session_path = str(BASE_DIR / reporter["session"])
    with TelegramClient(session_path, config.API_ID, config.API_HASH) as client:
        require_authorized(client, reporter)
        client.send_message(config.REWARDS_CHANNEL, text)
    log.info("Posted rewards summary to %s:\n%s", config.REWARDS_CHANNEL, text)


def main():
    # Each account is a fully independent Telegram session/connection, so
    # they run concurrently instead of one after another - this is the
    # biggest single speedup (was ~2 min/account run sequentially).
    all_wins: list[tuple[str, str, str]] = []
    with ThreadPoolExecutor(max_workers=len(config.ACCOUNTS)) as executor:
        future_to_account = {executor.submit(run_account, account): account for account in config.ACCOUNTS}
        for future in as_completed(future_to_account):
            account = future_to_account[future]
            label = account.get("label", account["phone"])
            try:
                all_wins.extend(future.result())
            except Exception:
                log.exception("Account %s failed entirely", label)

    try:
        post_rewards_summary(all_wins)
    except Exception:
        log.exception("Failed to post rewards summary")


if __name__ == "__main__":
    main()
