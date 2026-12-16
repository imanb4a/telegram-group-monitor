
import os
import json
import asyncio
from datetime import datetime, timezone

from telethon import TelegramClient
from telethon.sessions import StringSession

# Telegram settings
API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION = os.environ["TG_SESSION"]

# Source group
SOURCE_GROUP = -1001930293711

# Files
STATE_FILE = "state.json"
MEMBERS_FILE = "members.json"

# First run: scan only the latest 200 messages
FIRST_RUN_LIMIT = 200


def load_json(filename, default):
    if os.path.exists(filename):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return default


def save_json(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


async def main():
    state = load_json(STATE_FILE, {"last_message_id": 0})
    members = load_json(MEMBERS_FILE, {})

    last_message_id = int(state.get("last_message_id", 0))

    client = TelegramClient(
        StringSession(SESSION),
        API_ID,
        API_HASH
    )

    await client.start()

    try:
        group = await client.get_entity(SOURCE_GROUP)

        print(f"Monitoring group: {group.title}")
        print(f"Last processed ID: {last_message_id}")

        if last_message_id == 0:
            print("First run: scanning latest 200 messages")

            messages = client.iter_messages(
                group,
                limit=FIRST_RUN_LIMIT,
                reverse=True
            )
        else:
            print("Scanning new messages")

            messages = client.iter_messages(
                group,
                min_id=last_message_id,
                reverse=True
            )

        processed = 0

        async for message in messages:

            # Update checkpoint
            state["last_message_id"] = message.id

            if not message.sender_id:
                continue

            sender = await message.get_sender()

            # Only real human users
            if sender is None:
                continue

            if not hasattr(sender, "first_name"):
                continue

            if getattr(sender, "bot", False):
                continue

            user_id = str(sender.id)

            if user_id not in members:
                members[user_id] = {
                    "id": sender.id,
                    "first_name": sender.first_name or "",
                    "last_name": getattr(sender, "last_name", "") or "",
                    "username": getattr(sender, "username", None),
                    "first_seen": datetime.now(
                        timezone.utc
                    ).isoformat(),
                    "last_seen": None,
                    "message_count": 0
                }

            member = members[user_id]

            member["first_name"] = sender.first_name or ""
            member["last_name"] = getattr(
                sender, "last_name", ""
            ) or ""

            member["username"] = getattr(
                sender, "username", None
            )

            member["last_seen"] = (
                message.date.astimezone(
                    timezone.utc
                ).isoformat()
            )

            member["message_count"] += 1

            processed += 1

        save_json(STATE_FILE, state)
        save_json(MEMBERS_FILE, members)

        print(f"Processed human messages: {processed}")
        print(f"Total recorded users: {len(members)}")
        print(f"Last message ID: {state['last_message_id']}")

    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
