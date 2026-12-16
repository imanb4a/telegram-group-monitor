
import os
import asyncio
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.types import Chat, Channel
from telethon.utils import get_peer_id

async def main():
    api_id = int(os.environ["TG_API_ID"])
    api_hash = os.environ["TG_API_HASH"]
    session = os.environ["TG_SESSION"]

    client = TelegramClient(
        StringSession(session),
        api_id,
        api_hash
    )

    await client.start()

    print("=== GROUPS AND CHANNELS ===")

    async for dialog in client.iter_dialogs():
        entity = dialog.entity

        if isinstance(entity, Chat):
            print(f"GROUP | {dialog.name} | ID: {get_peer_id(entity)}")

        elif isinstance(entity, Channel):
            if getattr(entity, "megagroup", False):
                print(f"SUPERGROUP | {dialog.name} | ID: {get_peer_id(entity)}")
            elif getattr(entity, "broadcast", False):
                print(f"CHANNEL | {dialog.name} | ID: {get_peer_id(entity)}")

    await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
