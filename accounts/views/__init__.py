from accounts.views.login import LoginView
from accounts.views.token import CustomTokenRefreshView
from accounts.views.avatar_views import (
    get_avatar_file,
    update_avatar,
)
from accounts.views.profile_views import (
    get_profile,
    update_profile,
)
from accounts.views.resume_views import (
    get_resume_file,
    update_resume,
)

from accounts.views.logout import LogoutView
from accounts.views.register import RegisterView
from accounts.views.otp import SendOTPView

__all__ = [
    "LogoutView",
    "RegisterView",
    "SendOTPView",
    "LoginView",
    "CustomTokenRefreshView",
    "get_profile",
    "update_profile",
    "update_avatar",
    "get_avatar_file",
    "update_resume",
    "get_resume_file",
]
