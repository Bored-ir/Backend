
from django.urls import path

from core import views

app_name = "core"

urlpatterns = [
    path("", views.health_check, name="health"),
    path("django/", views.django_health, name="django-health"),
    path("database/", views.database_health, name="database-health"),
    path("redis/", views.redis_health, name="redis-health"),
    path("celery/", views.celery_health, name="celery-health"),
]
