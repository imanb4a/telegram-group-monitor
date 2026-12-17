
import asyncio
import json
import os
import re
import tempfile
from datetime import datetime, timezone

from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    UsernameInvalidError,
    UsernameNotOccupiedError,
    UserDeactivatedError,
)
from telethon.sessions import StringSession
from telethon.types import User

# ---------------- CONFIG ----------------

API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION = os.environ["TG_SESSION"]

INPUT_FILE = "usernames.json"
PROGRESS_FILE = "progress.json"
ADDED_USERS_FILE = "added_users.json"
CONSENTED_FILE = "consented_users.json"

CHECK_TIMEOUT = 15
CHECK_DELAY = 1.5
MAX_CHECKS_PER_RUN = 50

# فقط کاربران دارای رضایت پردازش می‌شوند.
SEND_MESSAGES = True

INVITE_MESSAGE = (
    "سلام 👋\n"
    "اگر تمایل داری به گروه ما بپیوندی، خوشحال می‌شیم میزبانت باشیم.\n\n"
    "برای دریافت لینک ورود، درخواستت رو ثبت کن. 🌹"
)

USERNAME_REGEX = re.compile(
    r"^[a-zA-Z][a-zA-Z0-9_]{3,30}[a-zA-Z0-9]$"
)


# ---------------- JSON HELPERS ----------------

def now():
    return datetime.now(timezone.utc).isoformat()


def load_json(path, default):
    if not os.path.exists(path):
        return default

    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot read {path}: {exc}") from exc


def save_json(path, data):
    directory = os.path.dirname(os.path.abspath(path))

    fd, temp_path = tempfile.mkstemp(
        dir=directory,
        prefix="tmp_",
        suffix=".json",
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())

        os.replace(temp_path, path)

    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def normalize_username(value):
    if not isinstance(value, str):
        return ""

    return value.strip().lstrip("@").lower()


def load_usernames():
    data = load_json(INPUT_FILE, [])

    if not isinstance(data, list):
        raise ValueError("usernames.json must be a list.")

    result = []
    seen = set()

    for item in data:
        if not isinstance(item, str):
            continue

        username = item.strip().lstrip("@")

        if not USERNAME_REGEX.fullmatch(username):
            print(f"[INVALID FORMAT] {item}")
            continue

        key = username.lower()

        if key not in seen:
            seen.add(key)
            result.append(username)

    return result


def load_progress():
    data = load_json(PROGRESS_FILE, {})

    if not isinstance(data, dict):
        raise ValueError("progress.json must be an object.")

    defaults = {
        "valid": [],
        "added": [],
        "skipped": [],
        "retryable_errors": [],
        "failed": [],
        "messages_sent": [],
    }

    for key, default in defaults.items():
        if not isinstance(data.get(key), list):
            data[key] = default

    return data


def load_consented_users():
    data = load_json(CONSENTED_FILE, [])

    if not isinstance(data, list):
        raise ValueError("consented_users.json must be a list.")

    result = set()

    for item in data:
        if isinstance(item, str):
            username = normalize_username(item)

        elif isinstance(item, dict):
            if item.get("consent") is not True:
                continue

            username = normalize_username(
                item.get("username", "")
            )

        else:
            continue

        if username:
            result.add(username)

    return result


def save_state(progress):
    save_json(PROGRESS_FILE, progress)


def get_names(bucket):
    result = set()

    for item in bucket:
        if isinstance(item, str):
            username = normalize_username(item)

        elif isinstance(item, dict):
            username = normalize_username(
                item.get("username", "")
            )

        else:
            continue

        if username:
            result.add(username)

    return result


def remove_from_bucket(bucket, username):
    key = normalize_username(username)

    return [
        item for item in bucket
        if (
            normalize_username(
                item if isinstance(item, str)
                else item.get("username", "")
            ) != key
        )
    ]


def record_error(progress, username, error, retryable=True):
    bucket = (
        "retryable_errors"
        if retryable
        else "failed"
    )

    existing = None

    for item in progress[bucket]:
        if (
            isinstance(item, dict)
            and normalize_username(item.get("username", "")) == normalize_username(username)
        ):
            existing = item
            break

    if existing:
        existing["attempts"] = existing.get("attempts", 1) + 1
        existing["error"] = str(error)
        existing["updated_at"] = now()

    else:
        progress[bucket].append({
            "username": username,
            "error": str(error),
            "attempts": 1,
            "updated_at": now(),
        })

    save_state(progress)


# ---------------- USER CHECK ----------------

async def check_user(client, username):
    return await asyncio.wait_for(
        client.get_entity(username),
        timeout=CHECK_TIMEOUT,
    )


async def check_phase(client, usernames, progress):
    print("[CHECK] Starting...")

    valid_names = get_names(progress["valid"])
    skipped_names = get_names(progress["skipped"])
    failed_names = get_names(progress["failed"])

    checked = 0

    for username in usernames:

        if checked >= MAX_CHECKS_PER_RUN:
            break

        key = normalize_username(username)

        if (
            key in valid_names
            or key in skipped_names
            or key in failed_names
        ):
            continue

        print(f"[CHECK] @{username}")

        try:
            user = await check_user(client, username)

            if not isinstance(user, User):
                raise ValueError("Resolved entity is not a user.")

            progress["valid"].append({
                "username": username,
                "user_id": user.id,
                "access_hash": user.access_hash,
                "checked_at": now(),
            })

            progress["retryable_errors"] = remove_from_bucket(
                progress["retryable_errors"],
                username,
            )

            save_state(progress)

            valid_names.add(key)

            print(f"[VALID] @{username}")

        except (UsernameInvalidError, UsernameNotOccupiedError, UserDeactivatedError) as exc:
            progress["skipped"].append({
                "username": username,
                "reason": type(exc).__name__,
                "at": now(),
            })

            save_state(progress)
            skipped_names.add(key)

            print(f"[SKIPPED] @{username}: {type(exc).__name__}")

        except FloodWaitError as exc:
            record_error(
                progress,
                username,
                f"FloodWait: {exc.seconds} seconds",
            )

            print(f"[FLOOD WAIT] @{username}")
            break

        except (asyncio.TimeoutError, TimeoutError) as exc:
            record_error(progress, username, "Timeout")
            print(f"[TIMEOUT] @{username}")

        except Exception as exc:
            record_error(progress, username, exc)
            print(f"[ERROR] @{username}: {exc}")

        checked += 1
        await asyncio.sleep(CHECK_DELAY)

    print(f"[CHECK DONE] Checked: {checked}")


# ---------------- CONSENTED MESSAGE DELIVERY ----------------

async def send_consented_messages(client, progress, consented):
    print("[MESSAGES] Starting consented message delivery...")

    sent_names = get_names(progress["messages_sent"])
    valid_by_name = {}

    for item in progress["valid"]:
        if isinstance(item, dict):
            key = normalize_username(item.get("username", ""))

            if key:
                valid_by_name[key] = item

    sent_count = 0

    for key, entry in valid_by_name.items():

        if key not in consented:
            continue

        if key in sent_names:
            continue

        try:
            user = await client.get_entity(key)

            await client.send_message(
                user,
                INVITE_MESSAGE,
            )

            progress["messages_sent"].append({
                "username": key,
                "user_id": getattr(user, "id", None),
                "sent_at": now(),
            })

            save_state(progress)

            sent_names.add(key)
            sent_count += 1

            print(f"[MESSAGE SENT] @{key}")

        except FloodWaitError as exc:
            record_error(
                progress,
                key,
                f"Message FloodWait: {exc.seconds}",
            )

            print("[FLOOD WAIT] Stopping message delivery.")
            break

        except Exception as exc:
            record_error(progress, key, exc)
            print(f"[MESSAGE ERROR] @{key}: {exc}")

    print(f"[MESSAGES DONE] Sent: {sent_count}")


# ---------------- MAIN ----------------

async def main():
    usernames = load_usernames()
    progress = load_progress()
    consented = load_consented_users()

    client = TelegramClient(
        StringSession(SESSION),
        API_ID,
        API_HASH,
    )

    try:
        print("[CONNECTING]")
        await client.start()
        print("[CONNECTED]")

        await check_phase(
            client,
            usernames,
            progress,
        )

        if SEND_MESSAGES:
            await send_consented_messages(
                client,
                progress,
                consented,
            )

        print("------------------------------")
        print("RUN FINISHED")
        print("Valid:", len(progress["valid"]))
        print("Messages sent:", len(progress["messages_sent"]))
        print("Skipped:", len(progress["skipped"]))
        print("Retryable:", len(progress["retryable_errors"]))
        print("Failed:", len(progress["failed"]))
        print("------------------------------")

    finally:
        if client.is_connected():
            await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
