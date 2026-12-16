
import asyncio
import traceback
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
    print("MONITOR STARTED", flush=True)

    state = load_json(STATE_FILE, {"last_message_id": 0})
    members = load_json(MEMBERS_FILE, {})

    last_message_id = int(state.get("last_message_id", 0))

    client = TelegramClient(
        StringSession(SESSION),
        API_ID,
        API_HASH,
        timeout=30,
        request_retries=2,
        connection_retries=2,
    )

    try:
        print("CONNECTING TO TELEGRAM...", flush=True)

        await client.start()

        print("TELEGRAM CONNECTED", flush=True)

        group = await client.get_entity(SOURCE_GROUP)

        print(f"GROUP: {group.title}", flush=True)
        print(f"LAST MESSAGE ID: {last_message_id}", flush=True)

        if last_message_id == 0:
            print(
                f"FIRST RUN: scanning latest {FIRST_RUN_LIMIT} messages",
                flush=True,
            )

            recent_messages = await client.get_messages(
                group,
                limit=FIRST_RUN_LIMIT,
            )

            messages = list(reversed(recent_messages))

        else:
            print("CHECKING NEW MESSAGES...", flush=True)

            messages = []

            async for message in client.iter_messages(
                group,
                min_id=last_message_id,
                reverse=True,
            ):
                messages.append(message)

        processed = 0
        new_users = 0
        sender_cache = {}

        for message in messages:
            state["last_message_id"] = max(
                int(state.get("last_message_id", 0)),
                message.id,
            )

            if not message.sender_id:
                continue

            sender_id = message.sender_id

            if sender_id not in sender_cache:
                sender_cache[sender_id] = await message.get_sender()

            sender = sender_cache[sender_id]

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

        print("--------------------------------", flush=True)
        print(f"PROCESSED MESSAGES: {processed}", flush=True)
        print(f"NEW USERS: {new_users}", flush=True)
        print(f"TOTAL USERS: {len(members)}", flush=True)
        print(
            f"LAST MESSAGE ID: {state['last_message_id']}",
            flush=True,
        )
        print("MONITOR FINISHED SUCCESSFULLY", flush=True)
        print("--------------------------------", flush=True)

    finally:
        await client.disconnect()
        print("TELEGRAM DISCONNECTED", flush=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception:
        print("MONITOR ERROR:", flush=True)
        traceback.print_exc()
        raise
