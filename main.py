
import asyncio
import traceback
from datetime import datetime, timezone

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.types import User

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


MAX_NEW_MESSAGES = 1000
SAVE_EVERY = 100
MESSAGE_TIMEOUT = 30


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
                f"FIRST RUN: scanning {FIRST_RUN_LIMIT} messages",
                flush=True,
            )

            iterator = client.iter_messages(
                group,
                limit=FIRST_RUN_LIMIT,
                reverse=False,
            )

            recent = []
            async for message in iterator:
                recent.append(message)

            messages = list(reversed(recent))

        else:
            print("CHECKING NEW MESSAGES...", flush=True)

            iterator = client.iter_messages(
                group,
                min_id=last_message_id,
                reverse=True,
                limit=MAX_NEW_MESSAGES,
            )

            messages = []
            async for message in iterator:
                messages.append(message)

        print(f"MESSAGES FOUND: {len(messages)}", flush=True)

        processed = 0
        new_users = 0
        sender_cache = {}

        for message in messages:

            if not message.sender_id:
                state["last_message_id"] = max(
                    int(state.get("last_message_id", 0)),
                    message.id,
                )
                continue

            sender_id = message.sender_id

            if sender_id not in sender_cache:
                try:
                    sender_cache[sender_id] = await asyncio.wait_for(
                        message.get_sender(),
                        timeout=MESSAGE_TIMEOUT,
                    )
                except asyncio.TimeoutError:
                    print(
                        f"Sender lookup timed out: {sender_id}",
                        flush=True,
                    )
                    continue

            sender = sender_cache[sender_id]

            if not isinstance(sender, User) or sender.bot:
                state["last_message_id"] = max(
                    int(state.get("last_message_id", 0)),
                    message.id,
                )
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
                    "last_name": sender.last_name or "",
                    "username": sender.username,
                    "first_seen": message_date,
                    "last_seen": message_date,
                    "message_count": 0,
                }
                new_users += 1

            member = members[user_id]

            member["first_name"] = sender.first_name or ""
            member["last_name"] = sender.last_name or ""
            member["username"] = sender.username
            member["last_seen"] = message_date
            member["message_count"] = (
                int(member.get("message_count", 0)) + 1
            )

            state["last_message_id"] = max(
                int(state.get("last_message_id", 0)),
                message.id,
            )

            processed += 1

            if processed % SAVE_EVERY == 0:
                save_json_atomic(STATE_FILE, state)
                save_json_atomic(MEMBERS_FILE, members)

                print(
                    f"PROGRESS: {processed}/{len(messages)}",
                    flush=True,
                )

        save_json_atomic(STATE_FILE, state)
        save_json_atomic(MEMBERS_FILE, members)

        print("--------------------------------")
        print(f"MESSAGES FOUND: {len(messages)}", flush=True)
        print(f"PROCESSED USERS' MESSAGES: {processed}", flush=True)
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
