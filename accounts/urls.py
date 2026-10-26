
from django.urls import path

from accounts.views import (
    get_avatar_file,
    get_profile,
    get_resume_file,
    login,
    refresh_token,
    update_avatar,
    update_profile,
    update_resume,
)
from accounts.views.register import RegisterView
from accounts.views.otp import SendOTPView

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
        login,
        name="login",
    ),
    path(
        "refresh/",
        refresh_token,
        name="refresh-token",
    ),

    # User profile
    path(
        "profile/",
        get_profile,
        name="get-profile",
    ),
    path(
        "profile/update/",
        update_profile,
        name="update-profile",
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
]
