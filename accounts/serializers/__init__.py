from accounts.serializers.avatar_serializers import (
    AvatarResponseSerializer,
    AvatarUpdateSerializer,
)
from accounts.serializers.login import LoginSerializer
from accounts.serializers.profile_serializers import (
    ProfileSerializer,
    ProfileUpdateSerializer,
)
from accounts.serializers.resume_serializers import (
    ResumeResponseSerializer,
    ResumeUpdateSerializer,
)
from accounts.serializers.otp import SendOTPSerializer
from accounts.serializers.register import RegisterSerializer

__all__ = [
    "LoginSerializer",
    "RegisterSerializer",
    "SendOTPSerializer",
    "ProfileSerializer",
    "ProfileUpdateSerializer",
    "AvatarUpdateSerializer",
    "AvatarResponseSerializer",
    "ResumeUpdateSerializer",
    "ResumeResponseSerializer",
]