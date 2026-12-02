# Copy this file to config.py and fill in real values. config.py is
# gitignored - it holds live credentials and phone numbers.

# Get API_ID / API_HASH at https://my.telegram.org -> API development tools
# The same api_id/api_hash can be reused for all your accounts - it identifies
# this script as an "app", not a specific Telegram user.
API_ID = 0
API_HASH = ""

# One entry per Telegram account to run this on. "session" is just the local
# session filename (kept in this folder) - pick any unique name per account.
# "skip_epic_gift": True skips Epic Gift for accounts that hit its real-money
# deposit gate (see README).
ACCOUNTS = [
    {"session": "account1", "phone": "+10000000001"},
    {"session": "account2", "phone": "+10000000002"},
]

# @username or phone number of the chat that "share message" tasks get sent
# to (one of your own other accounts, or your Saved Messages via "me").
SHARE_TARGET = "me"

# Channel every account's prize summary gets posted to at the end of a run.
# The FIRST account in ACCOUNTS is the one that actually sends the message,
# so it must be a member/admin able to post there.
REWARDS_CHANNEL = "your_channel_username"

# Optional referral payloads - the part after ?start= / ?startapp= in your own
# invite links. Only used the first time an account opens the app. Leave empty
# to skip.
BATTLEBALLS_REF = ""   # t.me/Battleballsbot?start=<this>
LUCKYGIFT_REF = ""     # t.me/luckygift_app?startapp=<this>
