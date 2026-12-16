
import os
import json
import logging
from datetime import datetime, timezone

from telethon import TelegramClient, events
from telethon.errors import FloodWaitError

# ---------------- CONFIG ----------------

API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION = os.environ["TG_SESSION"]

SOURCE_GROUP = -1001111111111

MEMBERS_FILE = "members.json"

# ----------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("TelegramMonitor")


def load_members():
    if not os.path.exists(MEMBERS_FILE):
        return {}

    try:
        with open(MEMBERS_FILE, "r", encoding="utf-8") as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError):
        logger.exception("خطا در خواندن فایل اعضا")
        return {}


def save_members(members):
    temp_file = MEMBERS_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(
            members,
            file,
            ensure_ascii=False,
            indent=2
        )

    os.replace(temp_file, MEMBERS_FILE)


members = load_members()


async def handle_new_message(event):
    try:
        if event.out:
            return

        sender = await event.get_sender()

        if not sender:
            return

        if getattr(sender, "bot", False):
            return

        if getattr(sender, "deleted", False):
            return

        user_id = str(sender.id)

        first_name = getattr(sender, "first_name", "") or ""
        last_name = getattr(sender, "last_name", "") or ""
        username = getattr(sender, "username", None)

        now = datetime.now(timezone.utc).isoformat()

        if user_id not in members:

            members[user_id] = {
                "user_id": sender.id,
                "first_name": first_name,
                "last_name": last_name,
                "username": username,
                "first_seen": now,
                "last_seen": now,
                "message_count": 1
            }

            logger.info(
                "کاربر جدید شناسایی شد: %s (%s)",
                first_name,
                user_id
            )

        else:

            members[user_id]["first_name"] = first_name
            members[user_id]["last_name"] = last_name
            members[user_id]["username"] = username
            members[user_id]["last_seen"] = now

            members[user_id]["message_count"] = (
                members[user_id].get("message_count", 0) + 1
            )

        save_members(members)

    except FloodWaitError as error:

        logger.warning(
            "محدودیت تلگرام: %s ثانیه",
            error.seconds
        )

    except Exception:

        logger.exception("خطا در پردازش پیام")


async def main():

    client = TelegramClient(
        "worker_session",
        API_ID,
        API_HASH
    )

    await client.start()

    logger.info("اتصال به تلگرام برقرار شد.")

    source = await client.get_entity(SOURCE_GROUP)

    logger.info("نظارت بر گروه شروع شد.")

    client.add_event_handler(
        handle_new_message,
        events.NewMessage(chats=source)
    )

    logger.info(
        "تعداد کاربران ثبت‌شده: %s",
        len(members)
    )

    try:
        await client.run_until_disconnected()

    finally:
        save_members(members)
        await client.disconnect()


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
