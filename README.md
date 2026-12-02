# auto-case-opening

Multi-account Telegram userbot that automatically claims the **free daily case / giftbox**
in Telegram case-opening mini apps — once every 24h per account — and posts a summary of
what was won to a Telegram channel of your choice.

| App | Bot | Notes |
|---|---|---|
| Gorilla Case | `@GorillaCaseBot` | daily case + channel-join / share tasks |
| Frog Case | `@FrogCaseBot` | same backend template as Gorilla Case |
| Epic Gift | `@epic_gift_bot` | different backend; see limitations |
| Rolls | `@rollsgame_bot` | free daily case |
| Lucky Gift | `@luckygift_app` | free 24h case (needs channel join) + daily task rewards |
| BattleBalls | `@Battleballsbot` | free daily case over socket.io (needs channel + chat join) |

## How it works

1. Logs into each of your Telegram accounts through [Telethon](https://github.com/LonamiWebs/Telethon) (saved `.session` files).
2. For every app, opens the mini app as that account (gets the WebApp `initData`) and talks to the app's API.
3. Claims the daily case, completes simple tasks (join channel, share message), and waits out short cooldowns instead of skipping the day.
4. Accounts run concurrently; each gets its own persisted anti-fraud fingerprint (`fingerprint_<session>.txt`).
5. At the end, the first account posts a short win summary to `REWARDS_CHANNEL`.

> **Prizes are only ever claimed/kept, never sold or exchanged.** No code here calls a sell/cashback endpoint, by design.

## Requirements

- Python 3.10+
- A Telegram API app: `api_id` / `api_hash` from <https://my.telegram.org> → *API development tools*
- One or more Telegram accounts (phone numbers) you own

```bash
pip install -r requirements.txt
```

## Setup

```bash
cp config.example.py config.py      # Windows: copy config.example.py config.py
```

Edit `config.py`:

| Setting | Meaning |
|---|---|
| `API_ID`, `API_HASH` | from my.telegram.org (one pair can be reused for all accounts) |
| `ACCOUNTS` | list of `{"session": "name", "phone": "+123..."}`; add `"skip_epic_gift": True` to skip Epic Gift for that account |
| `SHARE_TARGET` | chat the "share this" tasks are sent to (`"me"` = Saved Messages, or a username / chat id) |
| `BATTLEBALLS_REF`, `LUCKYGIFT_REF` | optional referral payloads (part after `?start=` / `?startapp=` of your invite link); only applied the first time an account opens the app |
| `REWARDS_CHANNEL` | channel username where the win summary is posted. The **first** account in `ACCOUNTS` posts it, so it must be able to post there |

### First login (once per account)

```bash
python login_account.py 0     # index into ACCOUNTS; asks for the code (+ 2FA password if set)
```

If the SMS/in-app code never arrives, log in with a QR code instead:

```bash
python login_qr.py 0          # scan the QR from Telegram → Settings → Devices → Link Desktop Device
```

Each login creates `<session>.session` in the project folder.

## Run

```bash
python daily_claim.py
```

Output goes to `daily_claim.log`.

### Schedule it daily

Windows (Task Scheduler):

```powershell
schtasks /create /tn "CaseDaily" /tr "python.exe C:\path\to\daily_claim.py" /sc daily /st 14:15
```

Linux/macOS (cron):

```cron
15 14 * * * cd /path/to/auto-case-opening && python3 daily_claim.py
```

Pick a time after every account's cooldown has reset.

## Adding another app

Apps built on the Gorilla/Frog Case template only need an entry in `apps.py`:

```python
{"name": "My Case", "bot_username": "MyCaseBot", "api_base": "https://api.example.app/v1"},
```

Apps with a different backend need their own module (see `epic_gift.py`, `rolls.py`) and a call in `daily_claim.py`.

## Limitations

- **Epic Gift** requires a real 0.1 TON deposit before a brand-new account can claim even the "free" box (`402 DEPOSIT_0_1_REQUIRED`). This is never automated — set `"skip_epic_gift": True` on those accounts.
- App APIs are unofficial and can change or break at any time.

## Security — read this

- `*.session` files are **live logins to your Telegram accounts**. Anyone with one has full access. Never share or commit them.
- `config.py` (API hash, phone numbers), `fingerprint_*.txt`, `daily_claim.log`, `qr.png` / `qr.html` are all git-ignored. Keep it that way.
- Use accounts you own and are fine risking: automation may violate the apps' or Telegram's terms and can get accounts limited or banned. **Use at your own risk.**

## Disclaimer

For educational purposes. Not affiliated with Telegram or any of the listed apps.

## License

[MIT](LICENSE)
