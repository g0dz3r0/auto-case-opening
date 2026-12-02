<div align="center">

# 🎁 auto-case-opening

**Multi-account Telegram userbot that claims free daily cases in Telegram mini-apps — automatically, every day.**

![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)
![Telethon](https://img.shields.io/badge/telethon-userbot-2CA5E0?logo=telegram&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-working-brightgreen)

</div>

Set it up once, schedule it, and every account you own collects its free daily case on every supported app, joins the required channels, finishes simple tasks and posts a summary of the wins to your channel.

## 📑 Contents

[Supported apps](#-supported-apps) · [How it works](#-how-it-works) · [Quick start](#-quick-start) · [Configuration](#%EF%B8%8F-configuration) · [Scheduling](#-scheduling) · [Project layout](#-project-layout) · [Add your own app](#-add-your-own-app) · [FAQ](#-faq) · [Security](#-security--read-this) · [License](#-license)

## 🎮 Supported apps

| | App | Bot | What gets claimed | Notes |
|---|---|---|---|---|
| 🦍 | **Gorilla Case** | `@GorillaCaseBot` | free daily case + tasks | channel join + share tasks |
| 🐸 | **Frog Case** | `@FrogCaseBot` | free daily case + tasks | same backend as Gorilla Case |
| 🎁 | **Epic Gift** | `@epic_gift_bot` | free daily giftbox + tasks | ⚠️ may require a deposit, see [FAQ](#-faq) |
| 🎲 | **Rolls** | `@rollsgame_bot` | free daily case | auto-joins required channels |
| 🍀 | **Lucky Gift** | `@luckygift_app` | free 24h case + daily task rewards | needs channel join |
| ⚽ | **BattleBalls** | `@Battleballsbot` | free daily case | needs channel + chat join, socket.io API |

> 🛑 **Prizes are only ever claimed and kept — never sold, withdrawn or exchanged.** No code in this repo calls a sell/cashback/withdraw endpoint, by design.

## 🔧 How it works

```
 your accounts (.session)                       each app
┌──────────────────────┐   initData   ┌───────────────────────────────┐
│  Telethon userbot    │ ───────────► │ log in → join channels →      │
│  (one per account,   │              │ open free case → claim tasks  │
│   run in parallel)   │ ◄─────────── │ → prize                       │
└──────────┬───────────┘     wins     └───────────────────────────────┘
           ▼
   📣 summary post to your channel
```

1. Logs into each Telegram account with [Telethon](https://github.com/LonamiWebs/Telethon).
2. Opens each mini app as that account to get the Telegram WebApp `initData`.
3. Talks to the app's API: joins required channels, opens the free case, completes simple tasks.
4. Waits out short cooldowns instead of skipping the day.
5. Each account gets its own anti-fraud fingerprint (`fingerprint_<session>.txt`).
6. The first account posts a short summary of all wins to `REWARDS_CHANNEL`.

## 🚀 Quick start

**You need:** Python 3.10+, and a Telegram API app (`api_id` / `api_hash`) from <https://my.telegram.org> → *API development tools*.

```bash
git clone https://github.com/g0dz3r0/auto-case-opening.git
cd auto-case-opening
pip install -r requirements.txt

cp config.example.py config.py       # Windows: copy config.example.py config.py
# edit config.py (see below)

python login_account.py 0            # log in account #0 (code + 2FA), repeat per account
python daily_claim.py                # run everything
```

No login code arriving? Log in with a QR code instead:

```bash
python login_qr.py 0     # Telegram → Settings → Devices → Link Desktop Device → scan
```

Each login creates a `<session>.session` file next to the scripts. Logs go to `daily_claim.log`.

## ⚙️ Configuration

Everything lives in `config.py` (git-ignored — it never gets committed).

| Setting | Required | Meaning |
|---|:-:|---|
| `API_ID`, `API_HASH` | ✅ | from my.telegram.org (one pair works for all accounts) |
| `ACCOUNTS` | ✅ | list of `{"session": "name", "phone": "+123..."}`; add `"skip_epic_gift": True` to skip Epic Gift for that account |
| `SHARE_TARGET` | ✅ | chat the "share this" tasks are sent to: `"me"` (Saved Messages), a `@username` or a chat id |
| `REWARDS_CHANNEL` | ✅ | channel username for the daily win summary. The **first** account in `ACCOUNTS` posts it, so it must be allowed to post there |
| `BATTLEBALLS_REF` | – | referral payload: the part after `?start=` in your invite link |
| `LUCKYGIFT_REF` | – | referral payload: the part after `?startapp=` in your invite link |

Referral payloads are optional and only take effect the **first** time an account opens an app. Leave them empty to skip.

Example:

```python
API_ID = 12345678
API_HASH = "0123456789abcdef0123456789abcdef"

ACCOUNTS = [
    {"session": "main",  "phone": "+10000000001"},
    {"session": "alt1",  "phone": "+10000000002", "skip_epic_gift": True},
]

SHARE_TARGET = "me"
REWARDS_CHANNEL = "my_rewards_channel"
```

## ⏰ Scheduling

Run once per day, at a time after every account's cooldown has reset.

**Windows (Task Scheduler)**

```powershell
schtasks /create /tn "CaseDaily" /tr "python.exe C:\path\to\daily_claim.py" /sc daily /st 14:15
```

**Linux / macOS (cron)**

```cron
15 14 * * * cd /path/to/auto-case-opening && python3 daily_claim.py
```

## 🗂 Project layout

```
daily_claim.py     entry point: runs all accounts in parallel, posts the summary
config.example.py  config template  →  copy to config.py
apps.py            registry of Gorilla/Frog-Case-style apps
common.py          shared helpers: initData, daily claim, tasks, fingerprints
epic_gift.py       Epic Gift (own backend)
rolls.py           Rolls
luckygift.py       Lucky Gift
battleballs.py     BattleBalls (socket.io)
login_account.py   interactive login (code + 2FA)
login_qr.py        QR-code login
```

## ➕ Add your own app

**Apps on the Gorilla/Frog Case template** only need a registry entry in `apps.py`:

```python
{"name": "My Case", "bot_username": "MyCaseBot", "api_base": "https://api.example.app/v1"},
```

**Apps with a different backend** get their own module (use `rolls.py` or `luckygift.py` as a template) exposing a `claim_...` function, plus a small `run_...` wrapper and a call in `run_account()` inside `daily_claim.py`.

Tip: open the mini app's JS bundle and look for the API host and endpoints; the login is almost always "send Telegram `initData`, get a token".

## ❓ FAQ

**Epic Gift says `402 DEPOSIT_0_1_REQUIRED`.**
Epic Gift needs a real 0.1 TON deposit before a *new* account can claim even the "free" box. This is never automated here. Set `"skip_epic_gift": True` on such accounts.

**An app stopped working.**
These are unofficial APIs; apps change them without notice. Check `daily_claim.log` — failures are logged per app and never stop the other apps or accounts.

**Login code never arrives.**
Use `python login_qr.py <index>`. Virtual/VoIP numbers are often blocked by Telegram.

**"X is not logged in" in the log.**
That account has no valid `.session`. Run `login_account.py` / `login_qr.py` for it. The run does not hang — it skips that account.

**Does it run on a server?**
Yes — any machine with Python. Log in locally first and copy the `.session` files, or log in over SSH with `login_qr.py`.

## 🔒 Security — read this

- `*.session` files are **live logins to your Telegram accounts**. Anyone holding one has full access. Never share or commit them.
- `config.py`, `fingerprint_*.txt`, `daily_claim.log`, `qr.png` and `qr.html` are git-ignored. Keep it that way.
- Use only accounts you own and can afford to lose: automation may violate the terms of Telegram or the apps and can get accounts limited or banned. **Use at your own risk.**

## 📄 License

[MIT](LICENSE) © g0dz3r0

*For educational purposes. Not affiliated with Telegram or any of the listed apps.*
