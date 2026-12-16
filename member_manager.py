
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
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except (ValueError, TypeError, AttributeError):
        return datetime.min.replace(tzinfo=timezone.utc)


def main():
    members = load_json(MEMBERS_FILE, {})
    added = load_json(ADDED_FILE, [])

    if not isinstance(members, dict):
        raise ValueError("ساختار members.json نامعتبر است.")

    added_ids = set()
    added_usernames = set()

    for item in added:
        if isinstance(item, dict):
            if item.get("user_id") is not None:
                added_ids.add(str(item["user_id"]))
            if item.get("username"):
                added_usernames.add(
                    str(item["username"]).lstrip("@").lower()
                )
        elif isinstance(item, str):
            added_usernames.add(item.lstrip("@").lower())

    ranked = []

    for key, info in members.items():
        if not isinstance(info, dict):
            continue

        user_id = str(info.get("id") or key)
        username = info.get("username")

        if not username:
            continue

        username = str(username).strip().lstrip("@")
        username_key = username.lower()

        if user_id in added_ids or username_key in added_usernames:
            continue

        ranked.append({
            "id": user_id,
            "username": username,
            "last_seen": parse_date(info.get("last_seen")),
        })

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

        if item["username"].lower() in seen_usernames:
            continue

        selected.append("@" + item["username"])
        seen_ids.add(item["id"])
        seen_usernames.add(item["username"].lower())

        if len(selected) == LIMIT:
            break

    save_json(USERNAMES_FILE, selected)

    print("--------------------------------")
    print("آخرین کاربران فعال گروه")
    print("تعداد انتخاب‌شده:", len(selected))
    print("تعداد حذف‌شده به دلیل سابقه ادد:", len(added_ids))
    print("فایل خروجی:", USERNAMES_FILE)
    print("--------------------------------")


if __name__ == "__main__":
    main()
