from django.db.models import Count
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from boards.models import BoardMember

from ..models import RetrospectiveEntry


class PublishedBySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()


class ReactionUserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()


class ReactionUsersSerializer(serializers.Serializer):
    like = ReactionUserSerializer(many=True)
    dislike = ReactionUserSerializer(many=True)


class RetrospectiveEntrySerializer(serializers.ModelSerializer):
    created_by = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    published_by = serializers.SerializerMethodField()
    reaction_users = serializers.SerializerMethodField()
    reactions = serializers.SerializerMethodField()
    my_reaction = serializers.SerializerMethodField()

    class Meta:
        model = RetrospectiveEntry
        fields = [
            "id",
            "retrospective_list",
            "content",
            "created_by",
            "can_delete",
            "is_anonymous",
            "is_visible",
            "is_initial",
            "status",
            "position",
            "created_at",
            "published_by",
            "published_at",
            "reactions",
            "reaction_users",
            "my_reaction",
        ]
        read_only_fields = [
            "id",
            "retrospective_list",
            "created_by",
            "can_delete",
            "is_visible",
            "is_initial",
            "published_by",
            "status",
            "created_at",
            "published_at",
            "reactions",
            "reaction_users",
            "my_reaction",
        ]

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_created_by(self, obj):
        if obj.is_anonymous:
            return None
        return obj.created_by_user_id

    @extend_schema_field(serializers.BooleanField())
    def get_can_delete(self, obj):
        request = self.context.get("request")
        return bool(
            request
            and request.user.is_authenticated
            and obj.created_by_user_id == request.user.pk
        )

    @extend_schema_field(PublishedBySerializer(allow_null=True))
    def get_published_by(self, obj):
        user = obj.published_by_user
        if user is None:
            return None
        return {"id": user.pk, "display_name": user.display_name}

    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_reactions(self, obj):
        counts = {"like": 0, "dislike": 0}
        rows = obj.reactions.values("reaction").annotate(total=Count("id"))
        for row in rows:
            counts[row["reaction"]] = row["total"]
        return counts

    @extend_schema_field(
        serializers.ChoiceField(choices=["like", "dislike"], allow_null=True)
    )
    def get_my_reaction(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        return obj.reactions.filter(user_id=request.user.pk).values_list(
            "reaction", flat=True
        ).first()

    @extend_schema_field(ReactionUsersSerializer())
    def get_reaction_users(self, obj):
        request = self.context.get("request")
        board = obj.retrospective_list.retrospective.board
        is_admin = bool(request and board.owner_id == request.user.pk)
        if request and not is_admin:
            is_admin = BoardMember.objects.filter(
                board=board, user=request.user, role=BoardMember.Role.ADMIN
            ).exists()
        if not is_admin:
            return {"like": [], "dislike": []}
        reactions = {"like": [], "dislike": []}
        for reaction in obj.reactions.select_related("user").order_by("user_id"):
            reactions[reaction.reaction].append(
                {"id": reaction.user_id, "display_name": reaction.user.display_name}
            )
        return reactions


class ReviewEntryRequestSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["accepted", "rejected"], required=False)
    is_visible = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide status and/or is_visible.")
        return attrs


class EntryReactionRequestSerializer(serializers.Serializer):
    reaction = serializers.ChoiceField(choices=["like", "dislike"])


class ReorderEntriesRequestSerializer(serializers.Serializer):
    entry_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=True
    )
