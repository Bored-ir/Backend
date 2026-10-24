from accounts.views.auth_views import login, refresh_token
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

__all__ = [
    "login",
    "refresh_token",
    "get_profile",
    "update_profile",
    "update_avatar",
    "get_avatar_file",
    "update_resume",
    "get_resume_file",
]