
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from boards.models import Board


class BoardDashboardQuerySerializer(serializers.Serializer):
    ACCESS_CHOICES = (
        ("all", "All boards"),
        ("manageable", "Manageable boards"),
    )

    search = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        trim_whitespace=True,
    )
    access = serializers.ChoiceField(
        choices=ACCESS_CHOICES,
        required=False,
        default="all",
    )


class BoardDashboardItemSerializer(serializers.ModelSerializer):
    access_label = serializers.SerializerMethodField()
    total_people_count = serializers.IntegerField(read_only=True)
    other_people_count = serializers.SerializerMethodField()

    class Meta:
        model = Board
        fields = [
            "id",
            "name",
            "description",
            "icon_id",
            "updated_at",
            "current_sprint_number",
            "is_public",
            "access_label",
            "total_people_count",
            "other_people_count",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.ChoiceField(choices=("manageable", "view_only")))
    def get_access_label(self, obj):
        user = self.context["request"].user

        if obj.owner_id == user.pk:
            return "manageable"

        if getattr(obj, "user_membership_role", None) == "admin":
            return "manageable"

        return "view_only"

    @extend_schema_field(serializers.IntegerField())
    def get_other_people_count(self, obj):
        return max(obj.total_people_count - 1, 0)


class WorkspaceBoardGroupSerializer(serializers.Serializer):
    workspace_name = serializers.CharField()
    board_count = serializers.IntegerField()
    boards = BoardDashboardItemSerializer(many=True)


class BoardDashboardResponseSerializer(serializers.Serializer):
    total_board_count = serializers.IntegerField()
    workspaces = WorkspaceBoardGroupSerializer(many=True)
