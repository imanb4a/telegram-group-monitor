
import os
import json
import asyncio
from datetime import datetime, timezone

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.utils import get_peer_id

# Telegram settings
API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION = os.environ["TG_SESSION"]

# Source group
SOURCE_GROUP = -1001930293711

# Storage files
STATE_FILE = "state.json"
MEMBERS_FILE = "members.json"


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

    group = await client.get_entity(SOURCE_GROUP)

    print(f"Monitoring group: {group.title}")
    print(f"Last processed message ID: {last_message_id}")

    processed = 0

    async for message in client.iter_messages(
        group,
        min_id=last_message_id,
        reverse=True
    ):
        # Advance checkpoint even for messages without a human sender
        state["last_message_id"] = message.id

        if message.sender_id is None:
            continue

        sender = await message.get_sender()

        # Ignore bots and non-user accounts
        if not sender or not hasattr(sender, "first_name"):
            continue

        if getattr(sender, "bot", False):
            continue

        user_id = str(sender.id)
        now = datetime.now(timezone.utc).isoformat()

        if user_id not in members:
            members[user_id] = {
                "id": sender.id,
                "first_name": sender.first_name or "",
                "last_name": getattr(sender, "last_name", "") or "",
                "username": getattr(sender, "username", None),
                "first_seen": now,
                "last_seen": now,
                "message_count": 0
            }

        member = members[user_id]

        member["first_name"] = sender.first_name or ""
        member["last_name"] = getattr(sender, "last_name", "") or ""
        member["username"] = getattr(sender, "username", None)
        member["last_seen"] = (
            message.date.astimezone(timezone.utc).isoformat()
        )
        member["message_count"] += 1

        processed += 1

    save_json(STATE_FILE, state)
    save_json(MEMBERS_FILE, members)

    print(f"New human messages processed: {processed}")
    print(f"Total recorded users: {len(members)}")
    print(f"Last message ID: {state['last_message_id']}")

    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
