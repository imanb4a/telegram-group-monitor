
import json
import os
import tempfile

MEMBERS_FILE = "members.json"
USERNAMES_FILE = "usernames.json"
ADDED_FILE = "added_users.json"

MAX_NEW_PER_RUN = 50


def load_json(path, default):
    if not os.path.exists(path):
        return default

    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, OSError):
        print(f"WARNING: Could not read {path}; using an empty default.")
        return default


def save_json(path, data):
    directory = os.path.dirname(path) or "."
    fd, temp_path = tempfile.mkstemp(
        dir=directory,
        prefix=".tmp_",
        suffix=".json"
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)

        os.replace(temp_path, path)

    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def normalize_username(value):
    if not isinstance(value, str):
        return ""

    value = value.strip().lstrip("@").lower()

    if not value:
        return ""

    return value


def get_added_usernames(data):
    result = set()

    if isinstance(data, list):
        entries = data
    elif isinstance(data, dict):
        entries = data.values()
    else:
        entries = []

    for entry in entries:
        if isinstance(entry, str):
            username = normalize_username(entry)
        elif isinstance(entry, dict):
            username = normalize_username(entry.get("username", ""))
        else:
            username = ""

        if username:
            result.add(username)

    return result


def get_member_records(data):
    if isinstance(data, dict):
        return list(data.values())

    if isinstance(data, list):
        return data

    return []


def main():
    members_data = load_json(MEMBERS_FILE, {})
    usernames_data = load_json(USERNAMES_FILE, [])
    added_data = load_json(ADDED_FILE, [])

    if not isinstance(usernames_data, list):
        print("WARNING: usernames.json was not a list. Starting a new queue.")
        usernames_data = []

    # Preserve all usernames already waiting in the queue.
    queue = []
    queued = set()

    for item in usernames_data:
        username = normalize_username(
            item.get("username", "") if isinstance(item, dict) else item
        )

        if username and username not in queued:
            queue.append(username)
            queued.add(username)

    added_usernames = get_added_usernames(added_data)

    # Collect new usernames from monitored members.
    candidates = []

    for member in get_member_records(members_data):
        if not isinstance(member, dict):
            continue

        username = normalize_username(member.get("username", ""))

        if not username:
            continue

        if username in queued or username in added_usernames:
            continue

        candidates.append(member)

    # Newest activity first.
    candidates.sort(
        key=lambda item: str(item.get("last_seen", "")),
        reverse=True
    )

    added_count = 0

    for member in candidates[:MAX_NEW_PER_RUN]:
        username = normalize_username(member.get("username", ""))

        if username and username not in queued:
            queue.append(username)
            queued.add(username)
            added_count += 1

    save_json(USERNAMES_FILE, queue)

    print("--------------------------------")
    print(f"Existing queued usernames: {len(queue) - added_count}")
    print(f"New usernames added: {added_count}")
    print(f"Total usernames in queue: {len(queue)}")
    print("--------------------------------")


if __name__ == "__main__":
    main()
