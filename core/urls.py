
from django.urls import path

from core import views

app_name = "core"

urlpatterns = [
    path("", views.health_check, name="health"),
    path("live/", views.liveness_check, name="live"),
    path("ready/", views.readiness_check, name="ready"),
]
