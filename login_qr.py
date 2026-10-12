import asyncio
import getpass
import os
import sys

import qrcode
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

import config

BASE = os.path.dirname(os.path.abspath(__file__))
QR_PNG = os.path.join(BASE, "qr.png")
QR_HTML = os.path.join(BASE, "qr.html")

HTML = (
    '<html><head><meta charset="utf-8"><meta http-equiv="refresh" content="3"></head>'
    '<body style="font-family:sans-serif;text-align:center">'
    "<h2>Telegram: Settings - Devices - Link Desktop Device, scan this</h2>"
    '<img src="qr.png" width="360"></body></html>'
)


def write_qr(url: str) -> None:
    qrcode.make(url).save(QR_PNG)


async def main(index: int) -> None:
    account = config.ACCOUNTS[index]
    client = TelegramClient(os.path.join(BASE, account["session"]), config.API_ID, config.API_HASH)
    await client.connect()
    if await client.is_user_authorized():
        me = await client.get_me()
        print(f"Already signed in as {me.first_name} (id={me.id})")
        await client.disconnect()
        return

    qr = await client.qr_login()
    write_qr(qr.url)
    with open(QR_HTML, "w", encoding="utf-8") as f:
        f.write(HTML)
    os.startfile(QR_HTML)
    print(f"Scan the QR in the browser with the phone of {account['phone']} ...")

    while True:
        try:
            await qr.wait(20)
            break
        except asyncio.TimeoutError:
            await qr.recreate()
            write_qr(qr.url)
        except SessionPasswordNeededError:
            await client.sign_in(password=getpass.getpass("2FA password: "))
            break

    me = await client.get_me()
    print(f"Signed in as {me.first_name} (id={me.id}, username={me.username})")
    await client.disconnect()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python login_qr.py <account_index>")
        sys.exit(1)
    asyncio.run(main(int(sys.argv[1])))
