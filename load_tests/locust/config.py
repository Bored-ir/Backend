"""Environment-backed settings for the isolated Locust suite."""

import os


HOST = os.getenv("LOCUST_HOST", "http://localhost:8000").rstrip("/")
PHONE = os.getenv("LOCUST_PHONE", "")
PASSWORD = os.getenv("LOCUST_PASSWORD", "")
RUN_ID = os.getenv("LOCUST_RUN_ID", "manual")
WAIT_MIN = float(os.getenv("LOCUST_WAIT_MIN", "1"))
WAIT_MAX = float(os.getenv("LOCUST_WAIT_MAX", "3"))

TASK_WEIGHTS = {
    "profile": int(os.getenv("LOCUST_WEIGHT_PROFILE", "5")),
    "member_profile": int(os.getenv("LOCUST_WEIGHT_MEMBER_PROFILE", "2")),
    "avatar": int(os.getenv("LOCUST_WEIGHT_AVATAR", "1")),
    "resume": int(os.getenv("LOCUST_WEIGHT_RESUME", "1")),
    "boards": int(os.getenv("LOCUST_WEIGHT_BOARDS", "5")),
    "board_details": int(os.getenv("LOCUST_WEIGHT_BOARD_DETAILS", "3")),
}

if WAIT_MIN < 0 or WAIT_MAX < WAIT_MIN:
    raise ValueError("LOCUST_WAIT_MIN/MAX must be non-negative and max >= min")
if any(weight < 1 for weight in TASK_WEIGHTS.values()):
    raise ValueError("Every LOCUST_WEIGHT_* value must be at least 1")
