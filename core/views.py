
from datetime import datetime, timezone

import redis
from celery import current_app
from django.conf import settings
from django.db import DatabaseError, connection
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers


class ComponentHealthSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=("healthy", "unhealthy"))
    connected = serializers.BooleanField(required=False)
    database = serializers.CharField(required=False)
    worker_responding = serializers.BooleanField(required=False)
    workers = serializers.ListField(child=serializers.CharField(), required=False)
    detail = serializers.CharField(required=False)


class HealthReportSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=("healthy", "unhealthy"))
    timestamp = serializers.DateTimeField()
    checks = serializers.DictField(child=serializers.JSONField())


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


def build_readiness_report():
    """Check dependencies required for the web app to serve requests."""
    checks = {
        "database": check_database(),
        "redis": check_redis(),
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


def health_report_response(report):
    return Response(
        report,
        status=(
            status.HTTP_200_OK
            if report["status"] == "healthy"
            else status.HTTP_503_SERVICE_UNAVAILABLE
        ),
    )


@extend_schema(
    tags=["Health"],
    summary="Check service health",
    description="Checks Django, database, Redis, and Celery worker health. Returns 503 if any component is unhealthy.",
    responses={
        200: HealthReportSerializer,
        503: OpenApiResponse(response=HealthReportSerializer, description="One or more components are unhealthy."),
    },
)
@api_view(["GET"])
def health_check(request):
    return health_report_response(build_health_report())


@extend_schema(
    tags=["Health"],
    summary="Check service liveness",
    description="Confirms that the Django application process is responding without checking dependencies.",
    responses={200: ComponentHealthSerializer},
)
@api_view(["GET"])
def liveness_check(request):
    return Response(check_django())


@extend_schema(
    tags=["Health"],
    summary="Check service readiness",
    description="Checks the database and Redis broker required by the web application. Returns 503 if either dependency is unavailable.",
    responses={
        200: HealthReportSerializer,
        503: OpenApiResponse(response=HealthReportSerializer, description="A required dependency is unavailable."),
    },
)
@api_view(["GET"])
def readiness_check(request):
    return health_report_response(build_readiness_report())
