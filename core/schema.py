from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme


class LoggingJWTScheme(SimpleJWTScheme):
    target_class = "core.authentication.LoggingJWTAuthentication"
