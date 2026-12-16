
import asyncio
from datetime import datetime, timezone

from telethon import TelegramClient
from telethon.sessions import StringSession

from config import (
    API_HASH,
    API_ID,
    FIRST_RUN_LIMIT,
    MEMBERS_FILE,
    SESSION,
    SOURCE_GROUP,
    STATE_FILE,
)

from storage import load_json, save_json_atomic


async def main():
    state = load_json(STATE_FILE, {"last_message_id": 0})
    members = load_json(MEMBERS_FILE, {})

    last_message_id = int(state.get("last_message_id", 0))

    client = TelegramClient(
        StringSession(SESSION),
        API_ID,
        API_HASH,
    )

    await client.start()

    try:
        group = await client.get_entity(SOURCE_GROUP)

        print(f"Group: {group.title}")
        print(f"Last message ID: {last_message_id}")

        if last_message_id == 0:
            print(f"First run: scanning {FIRST_RUN_LIMIT} messages")

            messages = client.iter_messages(
                group,
                limit=FIRST_RUN_LIMIT,
                reverse=True,
            )
        else:
            print("Checking new messages")

            messages = client.iter_messages(
                group,
                min_id=last_message_id,
                reverse=True,
            )

        processed = 0
        new_users = 0

        async for message in messages:

            state["last_message_id"] = message.id

            if not message.sender_id:
                continue

            sender = await message.get_sender()

            if sender is None:
                continue

            if not hasattr(sender, "first_name"):
                continue

            if getattr(sender, "bot", False):
                continue

            user_id = str(sender.id)

            message_date = (
                message.date.astimezone(timezone.utc).isoformat()
                if message.date
                else datetime.now(timezone.utc).isoformat()
            )

            if user_id not in members:
                members[user_id] = {
                    "id": sender.id,
                    "first_name": sender.first_name or "",
                    "last_name": getattr(sender, "last_name", "") or "",
                    "username": getattr(sender, "username", None),
                    "first_seen": message_date,
                    "last_seen": message_date,
                    "message_count": 0,
                }

                new_users += 1

            member = members[user_id]

            member["first_name"] = sender.first_name or ""
            member["last_name"] = getattr(sender, "last_name", "") or ""
            member["username"] = getattr(sender, "username", None)
            member["last_seen"] = message_date
            member["message_count"] = (
                int(member.get("message_count", 0)) + 1
            )

            processed += 1

        save_json_atomic(STATE_FILE, state)
        save_json_atomic(MEMBERS_FILE, members)

        print("--------------------------------")
        print(f"Processed messages: {processed}")
        print(f"New users: {new_users}")
        print(f"Total users: {len(members)}")
        print(f"Last message ID: {state['last_message_id']}")
        print("--------------------------------")

    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
