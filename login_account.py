import sys

from telethon.sync import TelegramClient

import config

if len(sys.argv) != 2:
    print("Usage: python login_account.py <account_index_starting_at_0>")
    sys.exit(1)

account = config.ACCOUNTS[int(sys.argv[1])]
print(f"Logging in session={account['session']!r} phone={account['phone']!r}")

with TelegramClient(account["session"], config.API_ID, config.API_HASH) as client:
    client.start(phone=account["phone"])
    me = client.get_me()
    print(f"Signed in as {me.first_name} (id={me.id})")
