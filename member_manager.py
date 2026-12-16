
import json
import os

MEMBERS_FILE = "members.json"
USERNAMES_FILE = "usernames.json"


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


def main():
    members = load_json(MEMBERS_FILE, {})

    unique_members = {}

    for key, info in members.items():
        user_id = str(info.get("id") or key)

        if user_id not in unique_members:
            unique_members[user_id] = info

    ranked_users = []

    for info in unique_members.values():
        username = info.get("username")

        if not username:
            continue

        ranked_users.append((
            int(info.get("message_count", 0)),
            "@" + username.lstrip("@")
        ))

    ranked_users.sort(key=lambda item: item[0], reverse=True)

    usernames = [username for count, username in ranked_users]

    save_json(USERNAMES_FILE, usernames)

    print("--------------------------------")
    print("تعداد یوزرنیم‌ها:", len(usernames))
    print("مرتب‌سازی از بیشترین پیام به کمترین")
    print("--------------------------------")


if __name__ == "__main__":
    main()
