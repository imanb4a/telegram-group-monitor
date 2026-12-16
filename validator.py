import asyncio
import json
import os
import random
import re
import tempfile
from datetime import datetime, timezone
from urllib.parse import urlparse

from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    InputUserDeactivatedError,
    UserChannelsTooMuchError,
    UserNotMutualContactError,
    UsernameInvalidError,
    UsernameNotOccupiedError,
    UserPrivacyRestrictedError,
)
from telethon.sessions import StringSession
from telethon.tl.functions.channels import InviteToChannelRequest
from telethon.tl.types import InputPeerUser, InputUser, User

# --- اطلاعات اتصال از متغیرهای محیطی ---
API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION = os.environ["TG_SESSION"]
TARGET_GROUP = os.environ.get("TG_TARGET_GROUP", "").strip() or "cutimant"

SESSION_NAME = StringSession(SESSION)

INPUT_FILE = "usernames.json"
PROGRESS_FILE = "progress.json"
ADDED_USERS_FILE = "added_users.json"

# --- حالت اجرا و حذف از لیست‌ها ---
# "check" = فقط چک و ذخیره valid در progress.json
# "add"   = فقط ادد کردن کاربران موجود در valid به گروه
# "both"  = ابتدا چک انجام می‌شود و سپس ادد شروع می‌شود
RUN_MODE = "both"
DRY_RUN = False                       # True = شبیه‌سازی بدون ادد واقعی | False = ادد واقعی
REMOVE_ADDED_FROM_INPUT_FILE = True   # True = حذف کاربر ثبت‌شده از usernames.json

# --- تایم‌بندی ضدبلاک (حدود هر ۱۵ دقیقه ۱۰ نفر) ---
CHECK_TIMEOUT = 10.0    # حداکثر زمان مجاز چک هر یوزرنیم (ثانیه)
CHECK_DELAY = 1.2         # وقفه بین چک کردن هر یوزرنیم (ثانیه)
MIN_ADD_DELAY = 75        # حداقل وقفه بین دو ادد موفق (ثانیه)
MAX_ADD_DELAY = 105       # حداکثر وقفه بین دو ادد موفق (ثانیه)
BATCH_SIZE = 10           # هر ۱۰ ادد موفق یک دسته
BATCH_PAUSE = 300         # استراحت اضافی پس از هر دسته ۱۰تایی (ثانیه)
MAX_ADDS_PER_RUN = 30     # سقف ادد موفق در هر بار اجرا

# قوانین یوزرنیم تلگرام: شروع با حرف انگلیسی، پایان با حرف یا عدد، طول ۵ تا ۳۲ کاراکتر، بدون __
TG_USERNAME_REGEX = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{3,30}[a-zA-Z0-9]$")

PERMANENT_SKIP_ERRORS = (
    UsernameInvalidError,
    UsernameNotOccupiedError,
    UserPrivacyRestrictedError,
    UserNotMutualContactError,
    UserChannelsTooMuchError,
    InputUserDeactivatedError,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def resolve_group_target(target):
    if isinstance(target, int):
        return target
    s = str(target).strip()
    if s.startswith(("http://", "https://", "t.me/", "telegram.me/")):
        normalized = s if s.startswith(("http://", "https://")) else f"https://{s}"
        parsed = urlparse(normalized)
        path_parts = [p for p in parsed.path.split("/") if p and p != "s"]
        if path_parts:
            s = path_parts[0]
    s = s.lstrip("@").strip()
    if s.lstrip("-").isdigit():
        return int(s)
    return s


def validate_username_format(raw_username: str) -> str:
    cleaned = raw_username.strip().lstrip("@")
    if not cleaned or "__" in cleaned or not TG_USERNAME_REGEX.match(cleaned):
        raise ValueError(f"فرمت یوزرنیم نامعتبر است: {raw_username!r}")
    return cleaned


def save_json(path: str, data) -> None:
    """ذخیره اتمیک فایل JSON با فایل موقت، flush و fsync."""
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)

    fd, temp_path = tempfile.mkstemp(
        dir=directory,
        prefix="tmp_",
        suffix=".json",
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2,
            )
            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_path, path)

    except Exception:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
        raise


def load_usernames() -> list[str]:
    """بررسی ساختار usernames.json، اعتبارسنجی فرمت و حذف تکراری‌ها با حفظ ترتیب."""
    if not os.path.exists(INPUT_FILE):
        raise FileNotFoundError(f"فایل {INPUT_FILE} یافت نشد.")

    try:
        with open(INPUT_FILE, "r", encoding="utf-8") as file:
            raw = json.load(file)
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"مشکل در خواندن یا ساختار JSON فایل {INPUT_FILE}: {exc}") from exc

    if not isinstance(raw, list):
        raise ValueError("usernames.json باید یک لیست JSON باشد.")

    result: list[str] = []
    seen: set[str] = set()

    for idx, item in enumerate(raw):
        if not isinstance(item, str):
            raise ValueError(f"آیتم ایندکس {idx} در {INPUT_FILE} باید رشته باشد.")

        username = validate_username_format(item)
        key = username.lower()
        if key not in seen:
            seen.add(key)
            result.append(username)

    return result


def remove_username_from_input_file(target_username: str) -> None:
    """حذف یوزرنیم از فایل usernames.json با حفظ ترتیب باقی‌مانده‌ها."""
    if not os.path.exists(INPUT_FILE):
        return

    with open(INPUT_FILE, "r", encoding="utf-8") as file:
        raw = json.load(file)

    if not isinstance(raw, list):
        return

    target_key = target_username.strip().lstrip("@").lower()
    updated = [
        item for item in raw
        if not (isinstance(item, str) and item.strip().lstrip("@").lower() == target_key)
    ]

    save_json(INPUT_FILE, updated)


def load_added_users() -> list[dict]:
    if not os.path.exists(ADDED_USERS_FILE):
        return []

    try:
        with open(ADDED_USERS_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"فایل {ADDED_USERS_FILE} خراب یا نامعتبر است: {exc}") from exc

    if not isinstance(data, list):
        raise ValueError(f"ساختار {ADDED_USERS_FILE} باید لیست باشد.")

    return data


def load_progress() -> dict:
    default = {
        "valid": [],
        "added": [],
        "skipped": [],
        "retryable_errors": [],
        "failed": [],
    }
    if not os.path.exists(PROGRESS_FILE):
        return default

    try:
        with open(PROGRESS_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"فایل {PROGRESS_FILE} خراب یا نامعتبر است: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"ساختار {PROGRESS_FILE} باید دیکشنری باشد.")

    for key in default:
        if key not in data or not isinstance(data[key], list):
            data[key] = []

    return data


def _item_username(entry) -> str | None:
    if isinstance(entry, str):
        return entry.strip().lstrip("@").lower()
    if isinstance(entry, dict) and entry.get("username"):
        return str(entry["username"]).strip().lstrip("@").lower()
    return None


def _item_user_id(entry) -> int | None:
    if isinstance(entry, dict) and entry.get("user_id") is not None:
        try:
            return int(entry["user_id"])
        except (TypeError, ValueError):
            return None
    return None


def is_duplicate_entry(bucket: list, username: str, user_id: int | None = None) -> bool:
    u_key = username.strip().lstrip("@").lower()
    for item in bucket:
        existing_u = _item_username(item)
        existing_id = _item_user_id(item)
        if existing_u and existing_u == u_key:
            return True
        if user_id is not None and existing_id is not None and existing_id == user_id:
            return True
    return False


def append_unique_entry(bucket: list, entry, username: str, user_id: int | None = None) -> bool:
    if is_duplicate_entry(bucket, username, user_id=user_id):
        return False
    bucket.append(entry)
    return True


def remove_from_valid(progress: dict, username: str, user_id: int | None = None) -> None:
    u_key = username.strip().lstrip("@").lower()
    progress["valid"] = [
        item for item in progress["valid"]
        if not (
            (_item_username(item) and _item_username(item) == u_key)
            or (user_id is not None and _item_user_id(item) is not None and _item_user_id(item) == user_id)
        )
    ]


def upsert_retryable_error(progress: dict, username: str, error_type: str, detail: str, user_id: int | None = None) -> None:
    u_key = username.lower()
    now_str = utc_now_iso()
    for item in progress["retryable_errors"]:
        if isinstance(item, dict) and _item_username(item) == u_key:
            item["attempts"] = int(item.get("attempts", 1)) + 1
            item["last_error_type"] = error_type
            item["last_error"] = detail
            item["updated_at"] = now_str
            if user_id is not None:
                item["user_id"] = user_id
            return

    progress["retryable_errors"].append({
        "username": username,
        "user_id": user_id,
        "attempts": 1,
        "last_error_type": error_type,
        "last_error": detail,
        "updated_at": now_str,
    })


def remove_retryable_error(progress: dict, username: str) -> None:
    u_key = username.lower()
    progress["retryable_errors"] = [
        item for item in progress["retryable_errors"]
        if _item_username(item) != u_key
    ]


def finalize_added_user(
    username: str,
    user_id: int | None,
    progress: dict,
    added_users: list[dict],
    remove_from_input: bool = True,
    source: str | None = None,
) -> None:
    """کاربر را در added_users.json و progress['added'] ثبت و از لیست‌های دیگر حذف می‌کند."""
    added_record = {
        "username": username,
        "user_id": user_id,
        "added_at": utc_now_iso(),
    }
    if source:
        added_record["source"] = source

    append_unique_entry(added_users, added_record, username, user_id=user_id)
    append_unique_entry(progress["added"], added_record, username, user_id=user_id)
    remove_from_valid(progress, username, user_id=user_id)
    remove_retryable_error(progress, username)

    save_json(ADDED_USERS_FILE, added_users)
    save_json(PROGRESS_FILE, progress)
    if remove_from_input:
        remove_username_from_input_file(username)


def get_permanently_handled_usernames(progress: dict, added_users: list[dict]) -> set[str]:
    handled: set[str] = set()
    for bucket_name in ("added", "skipped", "failed"):
        for item in progress[bucket_name]:
            u = _item_username(item)
            if u:
                handled.add(u)
    for item in added_users:
        u = _item_username(item)
        if u:
            handled.add(u)
    return handled


def get_known_valid_usernames(progress: dict) -> set[str]:
    known: set[str] = set()
    for item in progress["valid"]:
        u = _item_username(item)
        if u:
            known.add(u)
    return known


async def resolve_user_entity(
    client: TelegramClient,
    username: str,
    timeout: float = CHECK_TIMEOUT,
) -> tuple[User, InputUser]:
    print(f"    -> calling get_entity(@{username})...", flush=True)
    entity = await asyncio.wait_for(client.get_entity(username), timeout=timeout)
    print(f"    -> got entity for @{username}", flush=True)

    if not isinstance(entity, User) or not getattr(entity, "id", None):
        raise ValueError("موجودیت دریافت‌شده کاربر تلگرام نیست یا شناسه معتبر ندارد.")

    if isinstance(entity, InputUser):
        input_user = entity
    elif isinstance(entity, InputPeerUser):
        input_user = InputUser(user_id=entity.user_id, access_hash=entity.access_hash)
    else:
        input_user = InputUser(user_id=entity.id, access_hash=entity.access_hash)

    return entity, input_user


async def reset_client_connection(client: TelegramClient) -> None:
    """ریست اتصال تلگرام پس از تایم‌اوت برای جلوگیری از قفل ماندن ارتباط."""
    print("    -> resetting Telegram connection after timeout...", flush=True)
    try:
        await asyncio.wait_for(client.disconnect(), timeout=5.0)
    except Exception:
        pass
    try:
        await asyncio.wait_for(client.connect(), timeout=10.0)
        print("    -> reconnected", flush=True)
    except Exception as exc:
        print(f"    -> reconnect warning: {exc}", flush=True)


async def check_phase(client: TelegramClient, usernames: list[str], progress: dict, added_users: list[dict]) -> None:
    """مرحله ۱: بررسی و شناسایی کاربران معتبر با حفظ ترتیب فایل."""
    print("[PHASE 1] Starting username check...", flush=True)
    index = 0
    while index < len(usernames):
        username = usernames[index]
        u_key = username.lower()
        handled = get_permanently_handled_usernames(progress, added_users)
        known_valid = get_known_valid_usernames(progress)

        if u_key in handled or u_key in known_valid:
            index += 1
            continue

        print(f"[CHECK {index + 1}/{len(usernames)}] @{username}", flush=True)

        try:
            user_obj, _ = await resolve_user_entity(client, username, timeout=CHECK_TIMEOUT)
            record = {
                "username": username,
                "user_id": user_obj.id,
                "access_hash": user_obj.access_hash,
                "checked_at": utc_now_iso(),
            }
            append_unique_entry(progress["valid"], record, username, user_id=user_obj.id)
            remove_retryable_error(progress, username)
            save_json(PROGRESS_FILE, progress)

            print(f"[VALID] @{username} (id={user_obj.id})", flush=True)
            index += 1
            await asyncio.sleep(CHECK_DELAY)

        except PERMANENT_SKIP_ERRORS as exc:
            reason = type(exc).__name__
            append_unique_entry(
                progress["skipped"],
                {"username": username, "reason": reason, "at": utc_now_iso()},
                username,
            )
            remove_retryable_error(progress, username)
            save_json(PROGRESS_FILE, progress)

            print(f"[SKIP-PERMANENT] @{username} -> {reason}", flush=True)
            index += 1
            await asyncio.sleep(CHECK_DELAY)

        except FloodWaitError as exc:
            wait_sec = exc.seconds + 5
            print(f"[FLOOD WAIT] {exc.seconds}s requested on @{username}.", flush=True)
            upsert_retryable_error(progress, username, "FloodWaitError", f"Wait {exc.seconds}s")
            save_json(PROGRESS_FILE, progress)

            if exc.seconds > 60:
                print(f"[SKIP-TEMP FLOOD] @{username} -> flood wait > 60s, moving to next.", flush=True)
                index += 1
                await asyncio.sleep(CHECK_DELAY * 2)
            else:
                await asyncio.sleep(wait_sec)

        except (asyncio.TimeoutError, TimeoutError):
            print(f"[TIMEOUT > {CHECK_TIMEOUT:.0f}s] @{username} -> moving to added and skipping to next.", flush=True)
            finalize_added_user(
                username=username,
                user_id=None,
                progress=progress,
                added_users=added_users,
                remove_from_input=REMOVE_ADDED_FROM_INPUT_FILE,
                source="check_timeout_10s",
            )
            index += 1
            await reset_client_connection(client)
            await asyncio.sleep(CHECK_DELAY)

        except (ConnectionError, OSError) as exc:
            err_name = type(exc).__name__
            upsert_retryable_error(progress, username, err_name, str(exc))
            save_json(PROGRESS_FILE, progress)

            print(f"[TEMP-ERROR] @{username} ({err_name}): {exc}", flush=True)
            index += 1
            await reset_client_connection(client)
            await asyncio.sleep(CHECK_DELAY * 2)

        except Exception as exc:
            err_name = type(exc).__name__
            append_unique_entry(
                progress["failed"],
                {"username": username, "error_type": err_name, "error": str(exc), "at": utc_now_iso()},
                username,
            )
            save_json(PROGRESS_FILE, progress)

            print(f"[ERROR] @{username} ({err_name}): {exc}", flush=True)
            index += 1
            await asyncio.sleep(CHECK_DELAY)

    print(f"[PHASE 1 DONE] Pending valid users in queue: {len(progress['valid'])}", flush=True)


async def add_phase(
    client: TelegramClient,
    usernames: list[str],
    progress: dict,
    added_users: list[dict],
    group_input,
) -> int:
    """مرحله ۲: ادد کردن کاربران معتبر به گروه، ثبت در added و حذف از لیست‌ها (حتی در صورت عدم ادد)."""
    print(f"[PHASE 2] Starting group invite phase (DRY_RUN={DRY_RUN})...", flush=True)
    session_added = 0

    valid_by_key = {}
    for item in progress["valid"]:
        u = _item_username(item)
        if u:
            valid_by_key[u] = item

    ordered_keys = []
    seen_keys = set()
    for u in usernames:
        k = u.lower()
        if k in valid_by_key and k not in seen_keys:
            seen_keys.add(k)
            ordered_keys.append(k)
    for k in valid_by_key:
        if k not in seen_keys:
            seen_keys.add(k)
            ordered_keys.append(k)

    q_idx = 0
    while q_idx < len(ordered_keys):
        if not DRY_RUN and session_added >= MAX_ADDS_PER_RUN:
            print(f"[CAP REACHED] Reached MAX_ADDS_PER_RUN={MAX_ADDS_PER_RUN}. Run again later to continue.", flush=True)
            break

        key = ordered_keys[q_idx]
        entry = valid_by_key.get(key)
        if not entry:
            q_idx += 1
            continue

        username = entry.get("username") or key
        user_id = _item_user_id(entry)
        access_hash = entry.get("access_hash")

        already_added = (
            is_duplicate_entry(added_users, username, user_id=user_id)
            or is_duplicate_entry(progress["added"], username, user_id=user_id)
        )
        already_skipped = is_duplicate_entry(progress["skipped"], username, user_id=user_id)

        if already_added:
            if not DRY_RUN:
                finalize_added_user(
                    username=username,
                    user_id=user_id,
                    progress=progress,
                    added_users=added_users,
                    remove_from_input=REMOVE_ADDED_FROM_INPUT_FILE,
                    source="already_added",
                )
            q_idx += 1
            continue

        if already_skipped:
            q_idx += 1
            continue

        if not access_hash or not user_id:
            try:
                resolved_user, resolved_input = await resolve_user_entity(
                    client,
                    username,
                    timeout=CHECK_TIMEOUT,
                )
                user_id = resolved_user.id
                access_hash = resolved_input.access_hash
            except Exception as exc:
                err_name = type(exc).__name__
                print(f"[RESOLVE ERROR -> RECORDED IN ADDED] @{username} ({err_name}): {exc}", flush=True)
                if not DRY_RUN:
                    finalize_added_user(
                        username=username,
                        user_id=user_id,
                        progress=progress,
                        added_users=added_users,
                        remove_from_input=REMOVE_ADDED_FROM_INPUT_FILE,
                        source=f"resolve_failed:{err_name}",
                    )
                    session_added += 1
                q_idx += 1
                await asyncio.sleep(random.uniform(3, 6))
                continue

        input_user = InputUser(user_id=int(user_id), access_hash=int(access_hash))

        if DRY_RUN:
            print(f"[DRY-RUN ADD] Would process @{username} (id={user_id}) -> {ADDED_USERS_FILE} and remove from queues.", flush=True)
            q_idx += 1
            await asyncio.sleep(0.5)
            continue

        try:
            updates_result = await asyncio.wait_for(
                client(InviteToChannelRequest(
                    channel=group_input,
                    users=[input_user],
                )),
                timeout=15.0,
            )

            missing_ids: set[int] = set()
            for missing in getattr(updates_result, "missing_invitees", []) or []:
                m_uid = getattr(missing, "user_id", None)
                if m_uid is not None:
                    missing_ids.add(int(m_uid))

            was_missing = int(user_id) in missing_ids

            finalize_added_user(
                username=username,
                user_id=int(user_id),
                progress=progress,
                added_users=added_users,
                remove_from_input=REMOVE_ADDED_FROM_INPUT_FILE,
                source="missing_invitee" if was_missing else "invited",
            )

            session_added += 1
            if was_missing:
                print(f"[RECORDED IN ADDED (MISSING) #{session_added}] @{username} (id={user_id})", flush=True)
            else:
                print(f"[ADDED #{session_added}] @{username} (id={user_id})", flush=True)

            q_idx += 1

            if session_added < MAX_ADDS_PER_RUN:
                if session_added % BATCH_SIZE == 0:
                    print(f"[BATCH PAUSE] Sleeping {BATCH_PAUSE}s after {BATCH_SIZE} adds...", flush=True)
                    await asyncio.sleep(BATCH_PAUSE)
                else:
                    delay = random.uniform(MIN_ADD_DELAY, MAX_ADD_DELAY)
                    print(f"[WAIT] Sleeping {delay:.1f}s before next add...", flush=True)
                    await asyncio.sleep(delay)

        except FloodWaitError as exc:
            wait_sec = exc.seconds + 10
            print(f"[FLOOD WAIT ON ADD] {exc.seconds}s requested. Sleeping {wait_sec}s...", flush=True)
            await asyncio.sleep(wait_sec)

        except Exception as exc:
            err_name = type(exc).__name__
            finalize_added_user(
                username=username,
                user_id=user_id,
                progress=progress,
                added_users=added_users,
                remove_from_input=REMOVE_ADDED_FROM_INPUT_FILE,
                source=f"failed:{err_name}",
            )
            session_added += 1
            print(f"[RECORDED IN ADDED (ERROR) #{session_added}] @{username} ({err_name}): {exc}", flush=True)
            q_idx += 1
            await asyncio.sleep(random.uniform(3, 6))

    return session_added


async def main():
    if RUN_MODE not in ("check", "add", "both"):
        raise ValueError("RUN_MODE باید یکی از مقادیر 'check'، 'add' یا 'both' باشد.")

    usernames = load_usernames()
    progress = load_progress()
    added_users = load_added_users()

    client = TelegramClient(
        SESSION_NAME,
        API_ID,
        API_HASH,
    )

    session_added = 0

    try:
        print("[INFO] Connecting to Telegram...", flush=True)
        await client.start()
        print("[OK] Connected", flush=True)

        group_target = resolve_group_target(TARGET_GROUP)
        group_input = await asyncio.wait_for(client.get_input_entity(group_target), timeout=15.0)
        print(
            f"[INFO] Target group: {group_target} | Remaining in {INPUT_FILE}: {len(usernames)} | "
            f"RUN_MODE={RUN_MODE} | DRY_RUN={DRY_RUN}",
            flush=True,
        )

        if RUN_MODE in ("check", "both"):
            await check_phase(client, usernames, progress, added_users)

        if RUN_MODE in ("add", "both"):
            session_added = await add_phase(client, usernames, progress, added_users, group_input)

        print("--------------------------------", flush=True)
        print("RUN FINISHED", flush=True)
        print("Pending valid queue:", len(progress["valid"]), flush=True)
        print("Added this run:", session_added, flush=True)
        print(f"Total in {ADDED_USERS_FILE}:", len(added_users), flush=True)
        print("Skipped:", len(progress["skipped"]), flush=True)
        print("Retryable errors:", len(progress["retryable_errors"]), flush=True)
        print("Failed:", len(progress["failed"]), flush=True)
        print("--------------------------------", flush=True)

    finally:
        if client.is_connected():
            try:
                await asyncio.wait_for(client.disconnect(), timeout=5.0)
                print("[INFO] Disconnected", flush=True)
            except Exception as exc:
                print(f"[WARN] Disconnect failed/timed out: {exc}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())