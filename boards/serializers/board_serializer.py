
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

    class Meta:
        model = Board
        fields = [
            "id",
            "workspace_id",
            "name",
            "description",
            "owner",
            "current_sprint_number",
            "sprint_duration_days",
            "category",
            "background_color",
            "created_at",
            "updated_at",
            "is_archived",
        ]
        read_only_fields = fields


class RecentBoardSerializer(serializers.ModelSerializer):
    visited_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Board
        fields = ["id", "workspace_id", "name", "description", "is_archived", "updated_at", "visited_at"]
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

    background_color = serializers.RegexField(
        regex=r"^#[0-9A-Fa-f]{6}$",
        required=False,
        default="#FFFFFF",
        error_messages={
            "invalid": (
                "Enter a valid hexadecimal color, e.g. #FFFFFF."
            ),
        },
    )

    class Meta:
        model = Board
        fields = [
            "workspace_id",
            "name",
            "description",
            "sprint_duration_days",
            "category",
            "background_color",
        ]

    def validate_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Board name cannot be empty."
            )

        return value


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

    background_color = serializers.RegexField(
        regex=r"^#[0-9A-Fa-f]{6}$",
        required=False,
        error_messages={
            "invalid": (
                "Enter a valid hexadecimal color, e.g. #FFFFFF."
            ),
        },
    )

    is_archived = serializers.BooleanField(
        required=False,
    )

    class Meta:
        model = Board
        fields = [
            "name",
            "description",
            "sprint_duration_days",
            "category",
            "background_color",
            "is_archived",
        ]

    def validate_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Board name cannot be empty."
            )

        return value
