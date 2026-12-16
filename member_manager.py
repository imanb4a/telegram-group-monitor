
import json
import os

MEMBERS_FILE = "members.json"
PROCESSED_FILE = "processed.json"
CONSENT_FILE = "consented_users.json"
USERNAMES_FILE = "usernames.json"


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

    usernames = []
    seen = set()

    for user_id, info in unique_members.items():
        if not info.get("username"):
            continue

        username = "@" + info["username"].lstrip("@")
        normalized = username.lower()

        if normalized not in seen:
            seen.add(normalized)
            usernames.append(username)

    save_json(USERNAMES_FILE, usernames)

    print("--------------------------------")
    print("تعداد کل کاربران:", len(unique_members))
    print("تعداد یوزرنیم‌های استخراج‌شده:", len(usernames))
    print("تعداد کاربران دارای رضایت:", len(consented))
    print("--------------------------------")

    print("فایل usernames.json با موفقیت ذخیره شد.")


if __name__ == "__main__":
    main()
