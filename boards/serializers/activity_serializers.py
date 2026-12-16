from rest_framework import serializers

from boards.models import BoardActivity
from boards.services.activity_service import activity_description


class BoardActivitySerializer(serializers.ModelSerializer):

    description = serializers.SerializerMethodField()
    old_value = serializers.SerializerMethodField()
    new_value = serializers.SerializerMethodField()

    board_id = serializers.IntegerField(read_only=True)
    actor_id = serializers.IntegerField(read_only=True)

    actor_display_name = serializers.CharField(
        source="actor.display_name",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = BoardActivity
        fields = [
            "id",
            "board_id",
            "actor_id",
            "actor_display_name",
            "action",
            "target_type",
            "target_id",
            "field_name",
            "old_value",
            "new_value",
            "description",
            "created_at",
        ]

    def get_description(self, obj):
        return activity_description(
            obj.action,
            details=obj.details,
            member_name=self.context.get("member_names", {}).get(obj.target_id) if obj.target_type == "member" else None,
        )

    def get_old_value(self, obj):
        return obj.details.get("old_value")

    def get_new_value(self, obj):
        return obj.details.get("new_value")


class BoardActivityPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    limit = serializers.IntegerField()
    offset = serializers.IntegerField()
    results = BoardActivitySerializer(many=True)
