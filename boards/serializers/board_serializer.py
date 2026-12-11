
from datetime import date, datetime, time
from pathlib import Path

from django.utils import timezone
from rest_framework import serializers

from boards.models import Board, Workspace


class StrictInputMixin:
    """
    Reject fields that are not explicitly defined by a write serializer.
    """

    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            unknown_fields = set(data.keys()) - set(self.fields.keys())

            if unknown_fields:
                raise serializers.ValidationError(
                    {
                        field: ["This field is not allowed."]
                        for field in sorted(unknown_fields)
                    }
                )

        return super().to_internal_value(data)


class BoardSerializer(serializers.ModelSerializer):
    """
    Read serializer used for board API responses.
    """

    workspace_id = serializers.IntegerField(read_only=True)
    owner = serializers.PrimaryKeyRelatedField(read_only=True)
    background_image_url = serializers.SerializerMethodField()

    def get_background_image_url(self, obj):
        if not obj.background_image:
            return None
        from django.urls import reverse

        return reverse("boards:board-background", args=[obj.pk])

    class Meta:
        model = Board
        fields = [
            "id",
            "workspace_id",
            "name",
            "description",
            "owner",
            "current_sprint_number",
            "sprint_started_at",
            "sprint_duration_days",
            "category",
            "icon_id",
            "cover_image_id",
            "background_image_url",
            "created_at",
            "updated_at",
            "is_archived",
            "is_public",
        ]
        read_only_fields = fields


class RecentBoardSerializer(serializers.ModelSerializer):
    visited_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Board
        fields = ["id", "workspace_id", "name", "description", "icon_id", "cover_image_id", "is_archived", "is_public", "updated_at", "visited_at"]
        read_only_fields = fields


class BoardCreateSerializer(
    StrictInputMixin,
    serializers.ModelSerializer,
):
    """
    Serializer for creating a board.

    The client must provide a workspace ID and board name.
    The owner, current sprint number, and archive status are
    controlled by the backend.
    """

    workspace_id = serializers.PrimaryKeyRelatedField(
        source="workspace",
        queryset=Workspace.objects.all(),
        required=True,
    )

    name = serializers.CharField(
        max_length=255,
        required=True,
        trim_whitespace=True,
    )

    description = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )

    sprint_duration_days = serializers.IntegerField(
        min_value=1,
        max_value=365,
        required=False,
        default=14,
    )

    category = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default="",
        trim_whitespace=True,
    )

    icon_id = serializers.IntegerField(required=False, min_value=1, max_value=20, default=1)
    cover_image_id = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=20,
        allow_null=True,
        default=None,
    )

    is_public = serializers.BooleanField(
        required=False,
        default=False,
        help_text="Whether authenticated users without board membership can view this board.",
    )

    class Meta:
        model = Board
        fields = [
            "workspace_id",
            "name",
            "description",
            "sprint_duration_days",
            "category",
            "icon_id",
            "cover_image_id",
            "is_public",
        ]

    def validate_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Board name cannot be empty."
            )

        return value


class SprintStartDateTimeField(serializers.DateTimeField):
    """Accept a date-only value as local midnight or a full ISO datetime."""

    def to_internal_value(self, value):
        if isinstance(value, str) and len(value) == 10:
            try:
                start_date = date.fromisoformat(value)
            except ValueError:
                pass
            else:
                naive_start = datetime.combine(start_date, time.min)
                return timezone.make_aware(naive_start, timezone.get_current_timezone())
        return super().to_internal_value(value)


class BoardUpdateSerializer(
    StrictInputMixin,
    serializers.ModelSerializer,
):
    """
    Serializer for partial updates.

    Only supplied editable fields are changed. Workspace, owner,
    current sprint number, and timestamps cannot be changed.
    """

    name = serializers.CharField(
        max_length=255,
        required=False,
        trim_whitespace=True,
    )

    description = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    sprint_duration_days = serializers.IntegerField(
        min_value=1,
        max_value=365,
        required=False,
    )

    category = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )

    icon_id = serializers.IntegerField(required=False, min_value=1, max_value=20)

    cover_image_id = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=20,
        allow_null=True,
    )

    is_archived = serializers.BooleanField(
        required=False,
    )

    is_public = serializers.BooleanField(
        required=False,
        help_text="Whether authenticated users without board membership can view this board.",
    )

    sprint_started_at = SprintStartDateTimeField(
        required=False,
        help_text="Fixed start date of sprint 1. Accepts YYYY-MM-DD or an ISO datetime.",
    )

    class Meta:
        model = Board
        fields = [
            "name",
            "description",
            "sprint_duration_days",
            "sprint_started_at",
            "category",
            "icon_id",
            "cover_image_id",
            "is_archived",
            "is_public",
        ]

    def validate_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Board name cannot be empty."
            )

        return value


class BoardVisibilityUpdateSerializer(StrictInputMixin, serializers.Serializer):
    """Input for changing only a board's public/private visibility."""

    is_public = serializers.BooleanField(
        required=True,
        help_text="Whether authenticated users without board membership can view this board.",
    )


class BoardBackgroundUploadSerializer(serializers.Serializer):
    MAX_FILE_SIZE = 10 * 1024 * 1024
    ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

    image = serializers.ImageField(
        required=True,
        allow_empty_file=False,
        help_text="Upload a JPEG, PNG, GIF, or WEBP image up to 10 MB.",
    )

    def validate_image(self, value):
        if value.size > self.MAX_FILE_SIZE:
            raise serializers.ValidationError("Image size must not exceed 10 MB.")
        if Path(value.name).suffix.lower() not in self.ALLOWED_EXTENSIONS:
            raise serializers.ValidationError(
                "Allowed image extensions are JPG, JPEG, PNG, GIF, and WEBP."
            )
        return value
