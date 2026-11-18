from django.contrib import admin
from django.urls import include, path

from accounts.views.token import CustomTokenVerifyView

from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
    SpectacularRedocView,
)

urlpatterns = [
    # Django admin
    path("admin/", admin.site.urls),
    # Account endpoints: registration, login, refresh, profile, avatar, resume
    path(
        "api/accounts/",
        include("accounts.urls"),
    ),
    path(
        "api/boards/",
        include("boards.urls"),
    ),
    path(
        "api/retrospectives/",
        include("retrospectives.urls"),
    ),
    path(
        "api/burndown/",
        include("burndown.urls"),
    ),
    # Health checks
    path(
        "api/health/",
        include("core.urls"),
    ),
    # JWT token verification
    path(
        "api/token/verify/",
        CustomTokenVerifyView.as_view(),
        name="token-verify",
    ),
    # API schema
    path(
        "api/schema/",
        SpectacularAPIView.as_view(),
        name="schema",
    ),
    # Swagger UI
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    # ReDoc
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
    path(
        "captcha/",
        include("captcha.urls"),
    ),
]
