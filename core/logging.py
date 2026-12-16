import json
import logging
import math
import re
import traceback
from contextvars import ContextVar
from datetime import datetime, timezone

request_id_context = ContextVar("request_id", default=None)
user_id_context = ContextVar("user_id", default=None)
task_id_context = ContextVar("task_id", default=None)

SENSITIVE_KEYS = re.compile(r"password|passwd|secret|token|authorization|cookie|api.?key|otp|phone|mobile|captcha", re.I)
SENSITIVE_TEXT = re.compile(r"(?i)(authorization\s*[:=]\s*(?:bearer\s+)?|bearer\s+|(?:password|passwd|secret|token|api[_-]?key|otp|phone|mobile|cookie)\s*[:=]\s*)[^\s,;]+")
PHONE = re.compile(r"(?<!\d)(?:\+?98|0)9\d{9}(?!\d)")
INVITE_PATH = re.compile(r"(/invite-links/)[^/\s]+(/accept/?)")
URL_QUERY = re.compile(r"(/[^\s?\"]*)\?[^\s\"]+")
STANDARD_FIELDS = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}


def sanitize(value):
    if isinstance(value, dict):
        return {str(key): "[REDACTED]" if SENSITIVE_KEYS.search(str(key)) else sanitize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(item) for item in value]
    if isinstance(value, str):
        value = URL_QUERY.sub(r"\1?[REDACTED]", value)
        value = INVITE_PATH.sub(r"\1[REDACTED]\2", value)
        value = SENSITIVE_TEXT.sub(r"\1[REDACTED]", value)
        return PHONE.sub("[REDACTED]", value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return "[unsupported value]"


class RequestContextFilter(logging.Filter):
    def filter(self, record):
        request = getattr(record, "request", None)
        record.request_id = request_id_context.get() or getattr(request, "request_id", None)
        record.user_id = user_id_context.get()
        record.task_id = task_id_context.get()
        return True


class JSONFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": sanitize(record.getMessage()),
            "request_id": getattr(record, "request_id", None),
            "user_id": getattr(record, "user_id", None),
            "task_id": getattr(record, "task_id", None),
        }
        for key, value in record.__dict__.items():
            if key not in STANDARD_FIELDS and key not in payload and key != "request":
                payload[key] = "[REDACTED]" if SENSITIVE_KEYS.search(key) else sanitize(value)
        if record.exc_info:
            exception_type, _, tb = record.exc_info
            payload["exception"] = {
                "type": exception_type.__name__,
                "frames": [{"file": frame.filename, "line": frame.lineno, "function": frame.name} for frame in traceback.extract_tb(tb)],
            }
        return json.dumps(payload, ensure_ascii=False, default=str, allow_nan=False)
