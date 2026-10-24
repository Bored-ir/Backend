from pathlib import Path

from rest_framework import serializers


class AvatarUpdateSerializer(serializers.Serializer):
    image = serializers.ImageField(
        required=True,
        allow_empty_file=False,
        help_text="Choose a JPEG, PNG, GIF, or WEBP image from your computer.",
    )

    def validate_image(self, value):
        if value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError(
                "Image size must not exceed 5MB."
            )

        allowed_extensions = {
            ".jpg",
            ".jpeg",
            ".png",
            ".gif",
            ".webp",
        }

        extension = Path(value.name).suffix.lower()

        if extension not in allowed_extensions:
            raise serializers.ValidationError(
                "Allowed image extensions are JPG, JPEG, PNG, GIF, and WEBP."
            )

        return value


class AvatarResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()
    filename = serializers.CharField()