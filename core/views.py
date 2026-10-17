
from datetime import datetime, timezone

import redis
from celery import current_app
from django.conf import settings
from django.db import DatabaseError, connection
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response


def check_django():
    """The fact that this function runs means Django is responding."""
    return {
        "status": "healthy",
        "connected": True,
    }


def check_database():
    """Check that Django can execute a query against its database."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()

        return {
            "status": "healthy",
            "connected": True,
            "database": connection.vendor,
        }
    except DatabaseError:
        return {
            "status": "unhealthy",
            "connected": False,
            "database": connection.vendor,
        }


def check_redis():
    """Check whether Django can reach Redis and execute PING."""
    redis_url = (
        getattr(settings, "REDIS_URL", None)
        or getattr(settings, "CELERY_BROKER_URL", None)
    )

    if not redis_url:
        return {
            "status": "unhealthy",
            "connected": False,
            "detail": "Redis URL is not configured.",
        }

    client = None

    try:
        client = redis.Redis.from_url(
            redis_url,
            socket_connect_timeout=2,
            socket_timeout=2,
        )

        if client.ping():
            return {
                "status": "healthy",
                "connected": True,
            }

        return {
            "status": "unhealthy",
            "connected": False,
        }
    except Exception:
        return {
            "status": "unhealthy",
            "connected": False,
            "detail": "Redis connection or PING failed.",
        }
    finally:
        if client is not None:
            client.close()


def check_celery():
    """
    Check whether at least one Celery worker responds to a ping.

    This is a worker liveness check, not a guarantee that every
    registered task can execute successfully.
    """
    try:
        inspector = current_app.control.inspect(timeout=2.0)
        workers = inspector.ping() or {}

        if workers:
            return {
                "status": "healthy",
                "worker_responding": True,
                "workers": sorted(workers.keys()),
            }

        return {
            "status": "unhealthy",
            "worker_responding": False,
            "detail": "No Celery worker responded to ping.",
        }
    except Exception:
        return {
            "status": "unhealthy",
            "worker_responding": False,
            "detail": "Celery worker inspection failed.",
        }


def build_health_report():
    """Build a combined report for all components."""
    checks = {
        "django": check_django(),
        "database": check_database(),
        "redis": check_redis(),
        "celery": check_celery(),
    }

    healthy = all(
        check.get("status") == "healthy"
        for check in checks.values()
    )

    return {
        "status": "healthy" if healthy else "unhealthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }


@api_view(["GET"])
def health_check(request):
    report = build_health_report()

    response_status = (
        status.HTTP_200_OK
        if report["status"] == "healthy"
        else status.HTTP_503_SERVICE_UNAVAILABLE
    )

    return Response(report, status=response_status)


@api_view(["GET"])
def django_health(request):
    return Response({
        "status": "healthy",
        "service": "django",
    })


@api_view(["GET"])
def database_health(request):
    result = check_database()

    return Response(
        result,
        status=(
            status.HTTP_200_OK
            if result["status"] == "healthy"
            else status.HTTP_503_SERVICE_UNAVAILABLE
        ),
    )


@api_view(["GET"])
def redis_health(request):
    result = check_redis()

    return Response(
        result,
        status=(
            status.HTTP_200_OK
            if result["status"] == "healthy"
            else status.HTTP_503_SERVICE_UNAVAILABLE
        ),
    )


@api_view(["GET"])
def celery_health(request):
    result = check_celery()

    return Response(
        result,
        status=(
            status.HTTP_200_OK
            if result["status"] == "healthy"
            else status.HTTP_503_SERVICE_UNAVAILABLE
        ),
    )
