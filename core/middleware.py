
import logging
import time
import uuid

from asgiref.sync import iscoroutinefunction
from django.utils.decorators import sync_and_async_middleware

from core.logging import (
    request_id_context,
    user_id_context,
)


logger = logging.getLogger(__name__)


def get_request_user_id(request):
    user = getattr(request, "user", None)

    if user and getattr(user, "is_authenticated", False):
        return str(user.pk)

    return None


def log_response(request, response, start_time):
    duration_ms = (time.perf_counter() - start_time) * 1000

    if user_id_context.get() is None:
        user_id_context.set(get_request_user_id(request))

    status_code = response.status_code

    if status_code >= 500:
        log_level = logging.ERROR
    elif status_code >= 400:
        log_level = logging.WARNING
    else:
        log_level = logging.INFO

    logger.log(
        log_level,
        "HTTP request completed",
        extra={
            "event": "http.request.completed",
            "method": request.method,
            "path": request.resolver_match.route if request.resolver_match else "[unresolved]",
            "status_code": status_code,
            "duration_ms": round(duration_ms, 2),
        },
    )

    # Return the request ID to the client
    response["X-Request-ID"] = request.request_id

    return response


@sync_and_async_middleware
def request_logging_middleware(get_response):

    if iscoroutinefunction(get_response):

        async def middleware(request):
            start_time = time.perf_counter()

            request.request_id = str(uuid.uuid4())

            request_id_token = request_id_context.set(
                request.request_id
            )

            user_id_token = user_id_context.set(
                get_request_user_id(request)
            )

            try:
                response = await get_response(request)

                return log_response(
                    request,
                    response,
                    start_time,
                )

            finally:
                request_id_context.reset(request_id_token)
                user_id_context.reset(user_id_token)

    else:

        def middleware(request):
            start_time = time.perf_counter()

            request.request_id = str(uuid.uuid4())

            request_id_token = request_id_context.set(
                request.request_id
            )

            user_id_token = user_id_context.set(
                get_request_user_id(request)
            )

            try:
                response = get_response(request)

                return log_response(
                    request,
                    response,
                    start_time,
                )

            finally:
                request_id_context.reset(request_id_token)
                user_id_context.reset(user_id_token)

    return middleware
