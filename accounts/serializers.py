
from rest_framework import serializers

from accounts.models import Profile


class ProfileSerializer(serializers.ModelSerializer):
    """Serialize profile information without embedding file contents."""

    user_display_name = serializers.CharField(
        source="user.display_name",
        read_only=True,
    )
    user_phone_number = serializers.CharField(
        source="user.phone_number",
        read_only=True,
    )
    avatar = serializers.SerializerMethodField()
    resume = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = [
            "user_display_name",
            "user_phone_number",
            "avatar",
            "bio",
            "skills",
            "resume",
        ]
        read_only_fields = fields

    def get_avatar(self, obj):
        request = self.context.get("request")
        if not obj.avatar or request is None:
            return None

        from django.urls import reverse

        return request.build_absolute_uri(
            reverse("accounts:get-avatar-file")
        )

    def get_resume(self, obj):
        request = self.context.get("request")
        if not obj.resume or request is None:
            return None

        from django.urls import reverse

        return request.build_absolute_uri(
            reverse("accounts:get-resume-file")
        )


class ProfileUpdateSerializer(serializers.Serializer):
    """Accept only bio and skills for profile updates."""

    bio = serializers.CharField(
        required=True,
        allow_blank=True,
        max_length=10000,
    )
    skills = serializers.CharField(
        required=True,
        allow_blank=True,
        max_length=10000,
    )

    def to_internal_value(self, data):
        allowed_fields = {"bio", "skills"}
        unexpected_fields = set(data.keys()) - allowed_fields

        if unexpected_fields:
            raise serializers.ValidationError({
                field: ["This field is not allowed."]
                for field in sorted(unexpected_fields)
            })

        return super().to_internal_value(data)


class AvatarUpdateSerializer(serializers.Serializer):
    """Validate avatar uploads."""

    image = serializers.ImageField(
        required=True,
        allow_empty_file=False,
        help_text="Upload JPEG, PNG, GIF, or WEBP.",
    )

    def validate_image(self, value):
        if value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError(
                "Image file size exceeds the maximum allowed size of 5MB."
            )

        allowed_types = {
            "image/jpeg",
            "image/png",
            "image/gif",
            "image/webp",
        }
        if value.content_type not in allowed_types:
            raise serializers.ValidationError(
                "Unsupported image type. Allowed types: JPEG, PNG, GIF, WEBP."
            )

        return value


class ResumeUpdateSerializer(serializers.Serializer):
    """Validate resume uploads."""

    resume = serializers.FileField(
        required=True,
        allow_null=False,
    )

    def validate_resume(self, value):
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError(
                "Resume file size exceeds the maximum allowed size of 10MB."
            )

        allowed_types = {
            "application/pdf",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }
        if value.content_type not in allowed_types:
            raise serializers.ValidationError(
                "Unsupported file type. Allowed types: PDF, DOC, DOCX."
            )

        return value
