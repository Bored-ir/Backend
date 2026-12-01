from django.urls import path

from accounts.views import (
    get_avatar_file,
    get_profile,
    get_resume_file,
    update_avatar,
    update_profile,
    update_profile_theme,
    update_resume,
)
from accounts.views.register import RegisterView
from accounts.views.otp import SendOTPView
from accounts.views.logout import LogoutView
from accounts.views.login import LoginView
from accounts.views.token import CustomTokenRefreshView
from accounts.views.member_profile_views import member_avatar, member_profile, member_resume

from accounts.views.password_forgot import ForgotPasswordView
from accounts.views.verify_reset_otp import VerifyResetOTPView
from accounts.views.reset_password import ResetPasswordView
from accounts.views.change_password_init import ChangePasswordRequestOTPView

from accounts.views.captcha import CaptchaView


app_name = "accounts"

urlpatterns = [
    # Registration and OTP
    path(
        "register/",
        RegisterView.as_view(),
        name="register",
    ),
    path(
        "send-otp/",
        SendOTPView.as_view(),
        name="send-otp",
    ),
    # Authentication
    path(
        "login/",
        LoginView.as_view(),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
    path(
        "refresh/",
        CustomTokenRefreshView.as_view(),
        name="refresh-token",
    ),
    # User profile
    path(
        "profile/",
        get_profile,
        name="get-profile",
    ),
    path("profile/members/<int:user_id>/", member_profile, name="member-profile"),
    path("profile/members/<int:user_id>/resume/", member_resume, name="member-resume"),
    path("profile/members/<int:user_id>/avatar/", member_avatar, name="member-avatar"),
    path(
        "profile/update/",
        update_profile,
        name="update-profile",
    ),
    path(
        "profile/template/",
        update_profile_theme,
        name="update-profile-template",
    ),
    # Avatar
    path(
        "profile/avatar/",
        update_avatar,
        name="update-avatar",
    ),
    path(
        "profile/avatar/file/",
        get_avatar_file,
        name="get-avatar-file",
    ),
    # Resume
    path(
        "profile/resume/",
        update_resume,
        name="update-resume",
    ),
    path(
        "profile/resume/file/",
        get_resume_file,
        name="get-resume-file",
    ),
    path("password/forgot/", ForgotPasswordView.as_view(), name="password-forgot"),
    path(
        "password/verify-otp/", VerifyResetOTPView.as_view(), name="password-verify-otp"
    ),
    path("password/reset/", ResetPasswordView.as_view(), name="password-reset"),
    path(
        "change-password/request-otp/",
        ChangePasswordRequestOTPView.as_view(),
        name="change_password_request_otp",
    ),
    path("captcha/", CaptchaView.as_view(), name="captcha"),
]
