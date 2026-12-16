
import json
import os
from datetime import datetime, timezone

MEMBERS_FILE = "members.json"
USERNAMES_FILE = "usernames.json"
ADDED_FILE = "added_users.json"

LIMIT = 50


def load_json(filename, default):
    if not os.path.exists(filename):
        return default

    try:
        with open(filename, "r", encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, OSError):
        return default


def save_json(filename, data):
    temp = filename + ".tmp"

    with open(temp, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)

    os.replace(temp, filename)


def parse_date(value):
    try:
        result = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)

        return result

    except (ValueError, TypeError, AttributeError):
        return datetime.min.replace(tzinfo=timezone.utc)


def normalize_username(value):
    if not isinstance(value, str):
        return ""

    return value.strip().lstrip("@").lower()


def main():
    members = load_json(MEMBERS_FILE, {})
    added = load_json(ADDED_FILE, [])
    old_usernames = load_json(USERNAMES_FILE, [])

    if not isinstance(members, dict):
        raise ValueError("ساختار members.json نامعتبر است.")

    if not isinstance(added, list):
        added = []

    if not isinstance(old_usernames, list):
        old_usernames = []

    # کاربران قبلاً اضافه‌شده
    added_ids = set()
    added_usernames = set()

    for item in added:
        if isinstance(item, dict):
            if item.get("user_id") is not None:
                added_ids.add(str(item["user_id"]))

            username = normalize_username(item.get("username"))
            if username:
                added_usernames.add(username)

        elif isinstance(item, str):
            username = normalize_username(item)
            if username:
                added_usernames.add(username)

    # یوزرنیم‌های موجود در فهرست قبلی
    old_set = {
        normalize_username(item)
        for item in old_usernames
        if normalize_username(item)
    }

    ranked = []

    for key, info in members.items():
        if not isinstance(info, dict):
            continue

        user_id = str(info.get("id") or key)
        username = normalize_username(info.get("username"))

        if not username:
            continue

        # حذف افراد قبلاً اضافه‌شده
        if user_id in added_ids:
            continue

        if username in added_usernames:
            continue

        # حذف یوزرنیم‌های فهرست قبلی
        if username in old_set:
            continue

        ranked.append({
            "id": user_id,
            "username": username,
            "last_seen": parse_date(info.get("last_seen")),
        })

    # جدیدترین پیام‌ها در اولویت هستند
    ranked.sort(
        key=lambda item: item["last_seen"],
        reverse=True,
    )

    selected = []
    seen_ids = set()
    seen_usernames = set()

    for item in ranked:
        if item["id"] in seen_ids:
            continue

        if item["username"] in seen_usernames:
            continue

        selected.append("@" + item["username"])

        seen_ids.add(item["id"])
        seen_usernames.add(item["username"])

        if len(selected) >= LIMIT:
            break

    save_json(USERNAMES_FILE, selected)

    print("--------------------------------")
    print("MONITOR MEMBER MANAGER")
    print("--------------------------------")
    print("کل اعضای ثبت‌شده:", len(members))
    print("اعضای دارای یوزرنیم:", len(ranked))
    print("تعداد یوزرنیم‌های قدیمی:", len(old_set))
    print("تعداد افراد قبلاً اضافه‌شده:", len(added_ids))
    print("تعداد انتخاب‌شده:", len(selected))
    print("فایل خروجی:", USERNAMES_FILE)
    print("--------------------------------")


if __name__ == "__main__":
    main()
