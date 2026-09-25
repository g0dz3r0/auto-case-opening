# auto-case-opening

Multi-account Telegram userbot that claims the free daily case/giftbox on
Gorilla Case, Frog Case, and Epic Gift once every 24h per account, joins the
required channel/share tasks, and posts a summary of what was won to a
Telegram channel.

Prizes are only ever claimed/kept, never sold or exchanged - none of the code
here calls a sell/cashback endpoint on any app, by design.

## Setup

```bash
pip install -r requirements.txt
cp config.example.py config.py
```

Fill in `config.py`:
- `API_ID` / `API_HASH` from https://my.telegram.org
- `ACCOUNTS`: one `{"session": ..., "phone": ...}` per Telegram account
- `SHARE_TARGET`: chat the "share this" tasks get sent to
- `REWARDS_CHANNEL`: channel the daily win summary gets posted to

First run per account needs an interactive login (phone code, optional 2FA):

```bash
python login_account.py 0   # index into config.ACCOUNTS
```

Once every account has a saved `.session` file:

```bash
python daily_claim.py
```

Schedule it (Windows Task Scheduler example, once cooldowns are known to have
reset for every account):

```powershell
schtasks /create /tn "GorillaCaseDaily" /tr "python.exe C:\path\to\daily_claim.py" /sc daily /st 14:15
```

## Notes

- Epic Gift requires a real 0.1 TON deposit before a brand-new account can
  claim even the "free" daily box (`402 DEPOSIT_0_1_REQUIRED`). This is never
  automated here - set `"skip_epic_gift": True` on accounts that hit it.
- Each account gets its own persisted anti-fraud fingerprint
  (`fingerprint_<session>.txt`) so twinks don't all look like the same device.
- Accounts run concurrently (`ThreadPoolExecutor`); each thread needs its own
  asyncio event loop for Telethon's sync wrapper, handled in `run_account`.
