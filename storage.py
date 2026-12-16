
import json
import os
import tempfile


def load_json(filename, default):
    if not os.path.exists(filename):
        return default

    try:
        with open(filename, "r", encoding="utf-8") as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError):
        print(f"Warning: Could not read {filename}")
        return default


def save_json_atomic(filename, data):
    directory = os.path.dirname(filename) or "."

    fd, temp_path = tempfile.mkstemp(
        dir=directory,
        prefix="tmp_",
        suffix=".json"
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2
            )

        os.replace(temp_path, filename)

    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise
