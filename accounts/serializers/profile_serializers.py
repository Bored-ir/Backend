from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from accounts.models import Profile


class ProfileSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(
        source="user.display_name",
        read_only=True,
    )
    user_display_name = serializers.CharField(
        source="user.display_name",
        read_only=True,
    )
    user_phone_number = serializers.CharField(
        source="user.phone_number",
        read_only=True,
    )
    member_since = serializers.DateTimeField(
        source="user.created_at",
        read_only=True,
    )
    avatar = serializers.SerializerMethodField()
    resume = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = [
            "display_name",
            "user_display_name",
            "user_phone_number",
            "member_since",
            "avatar",
            "bio",
            "skills",
            "resume",
            "theme",
            "theme_mode",
        ]
        read_only_fields = fields

    def _get_file_url(self, obj, field_name, route_name):
        request = self.context.get("request")

        if not getattr(obj, field_name) or request is None:
            return None

        from django.urls import reverse

        return request.build_absolute_uri(reverse(route_name))

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_avatar(self, obj):
        return self._get_file_url(
            obj,
            "avatar",
            "accounts:get-avatar-file",
        )

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_resume(self, obj):
        return self._get_file_url(
            obj,
            "resume",
            "accounts:get-resume-file",
        )


class ProfileUpdateSerializer(serializers.Serializer):
    """Allow partial updates to editable profile fields."""

    display_name = serializers.CharField(required=False, max_length=50, trim_whitespace=True)

    bio = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=10000,
    )
    skills = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=10000,
    )
    theme = serializers.ChoiceField(
        choices=Profile.THEME_CHOICES,
        required=False,
        help_text="Theme identifier: theme_1, theme_2, or theme_3.",
    )
    theme_mode = serializers.ChoiceField(
        choices=Profile.THEME_MODE_CHOICES,
        required=False,
        help_text="Color mode: light or dark.",
    )

    def to_internal_value(self, data):
        allowed_fields = {
            "display_name",
            "bio",
            "skills",
            "theme",
            "theme_mode",
        }
        unexpected_fields = set(data.keys()) - allowed_fields

        if unexpected_fields:
            raise serializers.ValidationError({
                field: ["This field is not allowed."]
                for field in sorted(unexpected_fields)
            })

        return super().to_internal_value(data)

    def validate_display_name(self, value):
        if not value:
            raise serializers.ValidationError("Name cannot be empty.")
        return value

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide at least one field to update.")
        return attrs


class ProfileThemeUpdateSerializer(serializers.Serializer):
    """Validate a standalone theme/template and color mode update."""

    theme = serializers.ChoiceField(
        choices=Profile.THEME_CHOICES,
        required=False,
        help_text="Template identifier: theme_1, theme_2, or theme_3.",
    )
    theme_mode = serializers.ChoiceField(
        choices=Profile.THEME_MODE_CHOICES,
        required=False,
        help_text="Color mode: light or dark.",
    )

    def to_internal_value(self, data):
        allowed_fields = {"theme", "theme_mode"}
        unexpected_fields = set(data.keys()) - allowed_fields
        if unexpected_fields:
            raise serializers.ValidationError({
                field: ["This field is not allowed."]
                for field in sorted(unexpected_fields)
            })
        return super().to_internal_value(data)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Provide theme, theme_mode, or both."
            )
        return attrs
