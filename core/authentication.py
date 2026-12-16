from rest_framework_simplejwt.authentication import JWTAuthentication

from core.logging import user_id_context


class LoggingJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            user_id_context.set(str(result[0].pk))
        return result
