
import json
import os
from datetime import datetime, timezone

MEMBERS_FILE = "members.json"
PROCESSED_FILE = "processed.json"
CONSENT_FILE = "consented_users.json"


def load_json(filename, default):
    if not os.path.exists(filename):
        return default

    try:
        with open(filename, "r", encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, OSError):
        print(f"خطا در خواندن {filename}")
        return default


def save_json(filename, data):
    temp = filename + ".tmp"

    with open(temp, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)

    os.replace(temp, filename)


def main():
    members = load_json(MEMBERS_FILE, {})
    processed = load_json(PROCESSED_FILE, {})
    consented = load_json(CONSENT_FILE, {})

    unique_members = {}

    for key, info in members.items():
        user_id = str(info.get("id") or key)

        if user_id not in unique_members:
            unique_members[user_id] = info

    eligible = []

    for user_id, info in unique_members.items():
        if user_id not in consented:
            continue

        if user_id in processed:
            continue

        eligible.append({
            "id": int(user_id),
            "username": info.get("username"),
            "first_name": info.get("first_name", ""),
            "last_name": info.get("last_name", ""),
            "status": "consented"
        })

    print("تعداد کل کاربران:", len(unique_members))
    print("کاربران دارای رضایت:", len(consented))
    print("کاربران آماده بررسی:", len(eligible))

    save_json(PROCESSED_FILE, processed)

    print("مدیریت فهرست با موفقیت انجام شد.")


if __name__ == "__main__":
    main()
