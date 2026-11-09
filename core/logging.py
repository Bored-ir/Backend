
from contextvars import ContextVar
import logging


# Context shared by log messages during one request
request_id_context = ContextVar("request_id", default="-")
user_id_context = ContextVar("user_id", default="-")


class RequestContextFilter(logging.Filter):
    """
    Adds request_id and user_id to every log record.
    """

    def filter(self, record):
        record.request_id = request_id_context.get()
        record.user_id = user_id_context.get()

        return True
