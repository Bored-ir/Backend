import asyncio
import json
import logging
import sys
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.http import HttpResponse
from django.test import RequestFactory

from core.celery_logging import add_request_context, clear_task_context, set_task_context
from core.authentication import LoggingJWTAuthentication
from core.logging import JSONFormatter, RequestContextFilter, request_id_context, task_id_context, user_id_context
from core.middleware import request_logging_middleware


def test_json_formatter_redacts_nested_fields_and_exception():
    try:
        raise ValueError("secret OTP 123456")
    except ValueError:
        record = logging.LogRecord("test", logging.ERROR, __file__, 1, "phone=09123456789", (), sys.exc_info())
    record.data = {"password": "secret", "nested": [{"token": "abc"}], "safe": 3}
    RequestContextFilter().filter(record)
    output = JSONFormatter().format(record)
    data = json.loads(output)
    assert "\n" not in output
    assert data["data"] == {"password": "[REDACTED]", "nested": [{"token": "[REDACTED]"}], "safe": 3}
    assert data["exception"]["type"] == "ValueError"
    assert "09123456789" not in output and "123456" not in output
    assert data["timestamp"].endswith("Z")


def test_request_logs_route_template_and_returns_request_id(caplog):
    request = RequestFactory().get("/invite-links/private-token/accept/?token=private")
    request.resolver_match = SimpleNamespace(route="invite-links/<str:token>/accept/")
    handler = request_logging_middleware(lambda request: HttpResponse())
    with caplog.at_level(logging.INFO, logger="core.middleware"):
        response = handler(request)
    record = next(record for record in caplog.records if getattr(record, "event", None) == "http.request.completed")
    assert record.path == "invite-links/<str:token>/accept/"
    assert uuid.UUID(response["X-Request-ID"])
    assert request_id_context.get() is None


def test_celery_propagates_and_resets_request_context():
    request_id = str(uuid.uuid4())
    token = request_id_context.set(request_id)
    headers = {}
    add_request_context(headers=headers)
    request_id_context.reset(token)
    task = SimpleNamespace(request=SimpleNamespace(headers=headers))
    set_task_context(task_id="task-1", task=task)
    assert request_id_context.get() == request_id
    assert task_id_context.get() == "task-1"
    clear_task_context()
    assert request_id_context.get() is None
    assert task_id_context.get() is None


def test_console_handler_uses_stdout():
    assert settings.LOGGING["handlers"]["console"]["stream"] == "ext://sys.stdout"


def test_jwt_authentication_adds_user_to_context():
    token = user_id_context.set(None)
    try:
        user = SimpleNamespace(pk=42)
        with patch("rest_framework_simplejwt.authentication.JWTAuthentication.authenticate", return_value=(user, "jwt")):
            assert LoggingJWTAuthentication().authenticate(object()) == (user, "jwt")
        assert user_id_context.get() == "42"
    finally:
        user_id_context.reset(token)


def test_async_requests_have_isolated_ids():
    async def run():
        seen = []

        async def view(request):
            request.resolver_match = SimpleNamespace(route="example/")
            first = request_id_context.get()
            await asyncio.sleep(0)
            seen.append((first, request_id_context.get()))
            return HttpResponse()

        handler = request_logging_middleware(view)
        responses = await asyncio.gather(*(handler(RequestFactory().get("/example/")) for _ in range(2)))
        assert all(first == second for first, second in seen)
        assert len({first for first, _ in seen}) == 2
        assert {response["X-Request-ID"] for response in responses} == {first for first, _ in seen}
        assert request_id_context.get() is None

    asyncio.run(run())


def test_invitation_token_and_authorization_are_redacted():
    record = logging.LogRecord(
        "test", logging.INFO, __file__, 1,
        "GET /invite-links/secret-token/accept/?private=search-secret Authorization: Bearer abcdef", (), None,
    )
    output = JSONFormatter().format(record)
    assert "secret-token" not in output
    assert "abcdef" not in output
    assert "search-secret" not in output


def test_request_id_is_recovered_from_django_request_record():
    record = logging.LogRecord("django.request", logging.WARNING, __file__, 1, "error", (), None)
    record.request = SimpleNamespace(request_id="request-123")
    RequestContextFilter().filter(record)
    assert json.loads(JSONFormatter().format(record))["request_id"] == "request-123"
