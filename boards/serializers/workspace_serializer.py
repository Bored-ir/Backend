
from rest_framework import serializers

from boards.models import Workspace


class WorkspaceListSerializer(serializers.ModelSerializer):
    board_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Workspace
        fields = [
            "name",
            "created_at",
            "description",
            "board_count",
        ]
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
