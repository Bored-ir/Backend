
from rest_framework import serializers

from boards.models import Workspace


class RecentWorkspaceSerializer(serializers.ModelSerializer):
    visited_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Workspace
        fields = ["id", "name", "description", "icon_id", "created_at", "visited_at"]
        read_only_fields = fields


class WorkspaceListSerializer(serializers.ModelSerializer):
    board_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Workspace
        fields = [
            "id",
            "name",
            "created_at",
            "description",
            "board_count",
            "icon_id",
        ]
        read_only_fields = fields


class WorkspaceCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    icon_id = serializers.IntegerField(required=False, min_value=1, max_value=20, default=1)

    def validate_name(self, value):
        if not value:
            raise serializers.ValidationError("Workspace name cannot be empty.")
        return value


class WorkspaceDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workspace
        fields = ["id", "name", "description", "icon_id", "is_archived", "created_at", "updated_at"]
        read_only_fields = fields


class WorkspaceListQuerySerializer(serializers.Serializer):
    SORT_CHOICES = (
        ("recent", "Recently created"),
        ("most_board", "Most boards"),
    )

    search = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        trim_whitespace=True,
    )
    sort = serializers.ChoiceField(
        choices=SORT_CHOICES,
        required=False,
        default="recent",
    )


class WorkspaceUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, max_length=150, trim_whitespace=True)
    description = serializers.CharField(required=False, allow_blank=True)
    icon_id = serializers.IntegerField(required=False, min_value=1, max_value=20)
    is_archived = serializers.BooleanField(required=False)

    def to_internal_value(self, data):
        allowed = set(self.fields.keys())
        unknown = set(data.keys()) - allowed if hasattr(data, "keys") else set()
        if unknown:
            raise serializers.ValidationError({
                field: ["This field is not allowed."] for field in sorted(unknown)
            })
        return super().to_internal_value(data)

    def validate_name(self, value):
        if not value:
            raise serializers.ValidationError("Workspace name cannot be empty.")
        return value

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide at least one field to update.")
        return attrs
