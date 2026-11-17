from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from boards.models import BoardMember
from ..models import RetrospectiveList
from .entry_serializers import RetrospectiveEntrySerializer


class RetrospectiveListCreateSerializer(serializers.ModelSerializer):
    initial_comment = serializers.CharField(write_only=True, allow_blank=False)

    class Meta:
        model = RetrospectiveList
        fields = ["name", "description", "position", "initial_comment"]


class RetrospectiveListSerializer(serializers.ModelSerializer):
    entries = serializers.SerializerMethodField()

    class Meta:
        model = RetrospectiveList
        fields = [
            "id",
            "retrospective",
            "name",
            "description",
            "position",
            "is_archived",
            "entries",
            "created_at",
        ]
        read_only_fields = ["id", "retrospective", "created_at"]

    @extend_schema_field(RetrospectiveEntrySerializer(many=True))
    def get_entries(self, obj):
        entries = obj.entries.all()
        request = self.context.get("request")
        board = obj.retrospective.board
        is_admin = bool(
            request
            and (
                board.owner_id == request.user.pk
                or BoardMember.objects.filter(
                    board=board,
                    user=request.user,
                    role=BoardMember.Role.ADMIN,
                ).exists()
            )
        )
        if not is_admin:
            entries = entries.filter(status="accepted")
        return RetrospectiveEntrySerializer(
            entries, many=True, context=self.context
        ).data
