from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User, Profile, OTP
from .forms import UserCreationForm, UserChangeForm

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    model = User
    form = UserChangeForm
    add_form = UserCreationForm

    list_display = (
        "id",
        "phone_number",
        "display_name",
        "email",
        "is_phone_verified",
        "is_email_verified",
        "is_staff",
        "is_active",
        "created_at",
    )
    search_fields = ("phone_number", "display_name", "email")
    list_filter = (
        "is_active",
        "is_staff",
        "is_superuser",
        "is_phone_verified",
        "is_email_verified",
    )
    ordering = ("id",)
    filter_horizontal = ("groups", "user_permissions")
    readonly_fields = ("created_at",)

    fieldsets = (
        (None, {"fields": ("phone_number", "password")}),
        (
            "Personal information",
            {
                "fields": (
                    "display_name",
                    "email",
                    "is_phone_verified",
                    "is_email_verified",
                )
            },
        ),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "Important dates",
            {
                "fields": (
                    "last_login",
                    "date_joined",
                    "created_at",
                )
            },
        ),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "phone_number",
                    "display_name",
                    "email",
                    "password1",
                    "password2",
                    "is_staff",
                    "is_superuser",
                ),
            },
        ),
    )


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "get_email", "get_phone")
    search_fields = (
        "user__phone_number",
        "user__email",
        "user__display_name",
    )

    @admin.display(description="Email")
    def get_email(self, obj):
        return obj.user.email

    @admin.display(description="Phone")
    def get_phone(self, obj):
        return obj.user.phone_number


@admin.register(OTP)
class OTPAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "destination",
        "purpose",
        "created_at",
        "expires_at",
        "is_used",
        "attempt_count",
    )
    search_fields = ("destination", "purpose")
    list_filter = ("purpose", "is_used")
    ordering = ("-created_at",)
    readonly_fields = (
        "destination",
        "code",
        "purpose",
        "created_at",
        "expires_at",
        "is_used",
        "attempt_count",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
