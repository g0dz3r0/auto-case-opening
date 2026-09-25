# Registry of case-opening mini apps to automate.
# All observed apps share the same backend template (games/tasks/init endpoints),
# just with a different bot username and API host.

APPS = [
    {
        "name": "Gorilla Case",
        "bot_username": "GorillaCaseBot",
        "api_base": "https://api.gorilla-case.app/v1",
    },
    {
        "name": "Frog Case",
        "bot_username": "FrogCaseBot",
        "api_base": "https://api.frogstar.app/v1",
    },
    # Epic Gift runs on a different backend (task-v2 API) and is handled
    # separately in epic_gift.py / daily_claim.py's run_epic_gift().
]
