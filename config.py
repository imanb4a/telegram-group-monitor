
import os

# Telegram credentials (GitHub Secrets)
API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION = os.environ["TG_SESSION"]

# Source group
SOURCE_GROUP = -1001930293711

# First run: scan latest 500 messages
FIRST_RUN_LIMIT = 500

# Storage files
MEMBERS_FILE = "members.json"
STATE_FILE = "state.json"

# Activity settings
MIN_MESSAGES_REQUIRED = 1

# Safe processing delays (seconds)
MIN_DELAY_SEC = 1
MAX_DELAY_SEC = 2
