from datetime import datetime, timezone

import factory


class ComponentHealthFactory(factory.Factory):
    class Meta:
        model = dict

    status = "healthy"
    connected = True


class HealthReportFactory(factory.Factory):
    class Meta:
        model = dict

    status = "healthy"

    timestamp = factory.LazyFunction(
        lambda: datetime.now(timezone.utc).isoformat()
    )

    checks = factory.LazyFunction(
        lambda: {
            "django": ComponentHealthFactory(),
            "database": ComponentHealthFactory(),
            "redis": ComponentHealthFactory(),
            "celery": ComponentHealthFactory(
                worker_responding=True,
                workers=["celery@worker-1"],
            ),
        }
    )