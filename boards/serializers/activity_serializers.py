from rest_framework import serializers

from boards.models import BoardActivity


class BoardActivitySerializer(serializers.ModelSerializer):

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
            "field_name",
            "old_value",
            "new_value",
            "description",
            "created_at",
        ]


class BoardActivityPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    limit = serializers.IntegerField()
    offset = serializers.IntegerField()
    results = BoardActivitySerializer(many=True)
