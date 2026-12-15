import logging.config
import uuid
from contextvars import ContextVar

from celery.signals import before_task_publish, setup_logging, task_postrun, task_prerun
from django.conf import settings

from core.logging import request_id_context, task_id_context, user_id_context


task_context_tokens = ContextVar("task_context_tokens", default=None)


@setup_logging.connect
def configure_celery_logging(**kwargs):
    logging.config.dictConfig(settings.LOGGING)


@before_task_publish.connect
def add_request_context(headers=None, **kwargs):
    request_id = request_id_context.get()
    if headers is not None and request_id:
        headers["request_id"] = request_id


@task_prerun.connect
def set_task_context(task_id=None, task=None, **kwargs):
    headers = getattr(task.request, "headers", None) or {}
    request_id = headers.get("request_id")
    try:
        request_id = str(uuid.UUID(str(request_id))) if request_id else None
    except (ValueError, TypeError, AttributeError):
        request_id = None
    task_context_tokens.set((
        request_id_context.set(request_id),
        user_id_context.set(None),
        task_id_context.set(task_id),
    ))


@task_postrun.connect
def clear_task_context(**kwargs):
    tokens = task_context_tokens.get()
    if tokens:
        request_id_context.reset(tokens[0])
        user_id_context.reset(tokens[1])
        task_id_context.reset(tokens[2])
        task_context_tokens.set(None)
