from accounts.views.login import LoginView
from accounts.views.token import CustomTokenRefreshView
from accounts.views.avatar_views import (
    get_avatar_file,
    update_avatar,
)
from accounts.views.profile_views import (
    get_profile,
    update_profile,
    update_profile_theme,
)
from accounts.views.resume_views import (
    get_resume_file,
    update_resume,
)

from accounts.views.logout import LogoutView
from accounts.views.register import RegisterView
from accounts.views.otp import SendOTPView

from accounts.views.password_forgot import ForgotPasswordView
from accounts.views.verify_reset_otp import VerifyResetOTPView
from accounts.views.reset_password import ResetPasswordView
from accounts.views.change_password_init import ChangePasswordRequestOTPView
from accounts.views.captcha import CaptchaView


__all__ = [
    "CaptchaView",
    "ForgotPasswordView",
    "VerifyResetOTPView",
    "ResetPasswordView",
    "ChangePasswordRequestOTPView",
    "LogoutView",
    "RegisterView",
    "SendOTPView",
    "LoginView",
    "CustomTokenRefreshView",
    "get_profile",
    "update_profile",
    "update_profile_theme",
    "update_avatar",
    "get_avatar_file",
    "update_resume",
    "get_resume_file",
]
