from rest_framework_simplejwt.views import TokenRefreshView
from drf_spectacular.utils import extend_schema


class CustomTokenRefreshView(TokenRefreshView):
    @extend_schema(tags=["Auth"])
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)
