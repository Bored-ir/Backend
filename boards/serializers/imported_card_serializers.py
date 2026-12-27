from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from boards.models import Card, CardLabel, ImportedCard


User = get_user_model()


def _normalize_label_names(names):
    seen = set()
    result = []
    for name in names:
        cleaned = name.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
    return result


class ImportedCardAssigneeSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    display_name = serializers.CharField(read_only=True)


class ImportedCardLabelSerializer(serializers.Serializer):
    id = serializers.IntegerField(allow_null=True)
    name = serializers.CharField()
    color = serializers.CharField(allow_null=True)


class ImportedCardSerializer(serializers.ModelSerializer):
    board_id = serializers.IntegerField(read_only=True)
    label_names = serializers.ListField(
        child=serializers.CharField(),
        required=False,
    )
    label_ids = serializers.PrimaryKeyRelatedField(
        queryset=CardLabel.objects.all(),
        many=True,
        required=False,
        write_only=True,
        help_text=(
            "List of existing board label IDs. May be combined with "
            "label_names; unknown names are created when the card is "
            "transferred."
        ),
    )
    labels = serializers.SerializerMethodField()
    checklist_items = serializers.ListField(
        child=serializers.CharField(),
        required=False,
    )
    assignee_ids = serializers.PrimaryKeyRelatedField(
        source="assignees",
        queryset=User.objects.all(),
        many=True,
        required=False,
        write_only=True,
        help_text="List of user IDs who belong to this board.",
    )
    assignees = ImportedCardAssigneeSerializer(many=True, read_only=True)
    story_point = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
    )
    priority = serializers.ChoiceField(
        choices=Card.Priority.choices,
        required=False,
    )
    title = serializers.CharField(max_length=255)

    class Meta:
        model = ImportedCard
        fields = [
            "id",
            "board_id",
            "title",
            "description",
            "priority",
            "story_point",
            "due_date",
            "label_names",
            "label_ids",
            "labels",
            "checklist_items",
            "assignees",
            "assignee_ids",
            "position",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "board_id",
            "position",
            "created_at",
            "updated_at",
        ]

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Title cannot be empty.")
        return value

    def validate_label_names(self, value):
        return _normalize_label_names(value)

    def validate_checklist_items(self, value):
        return [item.strip() for item in value if item.strip()]

    def _board_label_map(self, board_id):
        cache = getattr(self, "_label_map_cache", None)
        if cache is None or cache[0] != board_id:
            cache = (
                board_id,
                {
                    label.name.lower(): label
                    for label in CardLabel.objects.filter(board_id=board_id)
                },
            )
            self._label_map_cache = cache
        return cache[1]

    @extend_schema_field(ImportedCardLabelSerializer(many=True))
    def get_labels(self, obj):
        names = obj.label_names or []
        if not names:
            return []
        existing = self._board_label_map(obj.board_id)
        result = []
        for name in names:
            label = existing.get(name.lower())
            if label is not None:
                result.append(
                    {"id": label.pk, "name": label.name, "color": label.color}
                )
            else:
                result.append({"id": None, "name": name, "color": None})
        return result

    def validate(self, attrs):
        board = self.context.get("board")
        assignees = attrs.get("assignees")
        if assignees is not None and board is not None:
            assignee_ids = {user.pk for user in assignees}
            if len(assignee_ids) != len(assignees):
                raise serializers.ValidationError(
                    {"assignee_ids": "Duplicate assignees are not allowed."}
                )
            allowed_ids = set(
                board.memberships.values_list("user_id", flat=True)
            ) | {board.owner_id}
            if not assignee_ids.issubset(allowed_ids):
                raise serializers.ValidationError(
                    {
                        "assignee_ids": (
                            "Every assignee must belong to this board."
                        )
                    }
                )

        label_ids = attrs.pop("label_ids", None)
        if label_ids is not None:
            if board is not None and any(
                label.board_id != board.pk for label in label_ids
            ):
                raise serializers.ValidationError(
                    {"label_ids": "Choose labels from this board."}
                )
            names = [label.name for label in label_ids]
            if "label_names" in attrs:
                names = names + list(attrs["label_names"])
            attrs["label_names"] = _normalize_label_names(names)

        return attrs


class TransferImportedCardsSerializer(serializers.Serializer):
    imported_card_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )
    board_list_id = serializers.IntegerField(min_value=1)

    def validate_imported_card_ids(self, value):
        if len(set(value)) != len(value):
            raise serializers.ValidationError(
                "Duplicate imported card IDs are not allowed."
            )
        return value


class CsvImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField(
        help_text=(
            "A UTF-8 or Windows-1256 .csv file (max 50 MB) following the "
            "CSV-to-card template. Only CSV files are accepted."
        )
    )
