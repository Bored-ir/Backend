from rest_framework import serializers
from django.db.models import Q
from drf_spectacular.utils import extend_schema_field

from boards.models import BoardMember
from ..models import RetrospectiveList
from .entry_serializers import RetrospectiveEntrySerializer


class RetrospectiveListCreateSerializer(serializers.ModelSerializer):
    initial_comment = serializers.CharField(write_only=True, allow_blank=False)

    class Meta:
        model = RetrospectiveList
        fields = ["name", "description", "position", "initial_comment"]


class RetrospectiveListUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = RetrospectiveList
        fields = ["name"]

    def validate_name(self, value):
        value = value.strip()
        retrospective = self.instance.retrospective
        existing = retrospective.lists.filter(name__iexact=value)
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if not value:
            raise serializers.ValidationError("List name cannot be empty.")
        if existing.exists():
            raise serializers.ValidationError(
                "A list with this name already exists in this retrospective."
            )
        return value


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
            request = self.context.get("request")
            visible_to_member = Q(status="accepted", is_visible=True)
            if request:
                visible_to_member |= Q(
                    status="pending", created_by_user_id=request.user.pk
                )
            entries = entries.filter(visible_to_member)
        return RetrospectiveEntrySerializer(
            entries, many=True, context=self.context
        ).data
