from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from django.utils import timezone

from boards.models import (
    BoardList,
    Card,
    CardAttachment,
    CardLabel,
    CardChecklist,
    ChecklistItem,
    Comment,
)
from accounts.models import User


class CardLabelSerializer(serializers.ModelSerializer):
    color = serializers.RegexField(
        regex=r"^#[0-9A-Fa-f]{6}$",
        required=False,
        default="#808080",
        help_text="Label color as a six-digit hexadecimal value, for example #7C3AED.",
    )

    class Meta:
        model = CardLabel
        fields = ["id", "name", "color"]
        read_only_fields = ["id"]

    def validate_name(self, value):
        value = value.strip()
        board = self.context["board"]
        existing = CardLabel.objects.filter(board=board, name__iexact=value)
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if not value:
            raise serializers.ValidationError("Label name cannot be empty.")
        if existing.exists():
            raise serializers.ValidationError("This label already exists on the board.")
        return value


class ChecklistItemSerializer(serializers.ModelSerializer):
    story_point = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    is_completed = serializers.BooleanField(required=False, default=False)
    position = serializers.IntegerField(read_only=True)

    class Meta:
        model = ChecklistItem
        fields = ["id", "content", "story_point", "is_completed", "position", "completed_by_user", "completed_at", "created_at"]
        read_only_fields = ["id", "completed_by_user", "completed_at", "created_at"]


class CardChecklistSerializer(serializers.ModelSerializer):
    items = ChecklistItemSerializer(many=True, read_only=True)

    class Meta:
        model = CardChecklist
        fields = ["id", "title", "items", "created_at"]
        read_only_fields = ["id", "created_at"]


class AssigneeSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    display_name = serializers.CharField(read_only=True)


class CommentSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    display_name = serializers.CharField(source="user.display_name", read_only=True)
    content = serializers.CharField(
        help_text="Raw Markdown text. The API stores and returns it without rendering it to HTML."
    )

    class Meta:
        model = Comment
        fields = ["id", "user_id", "display_name", "content", "created_at", "updated_at"]
        read_only_fields = ["id", "user_id", "display_name", "created_at", "updated_at"]


class CommentUpdateSerializer(serializers.ModelSerializer):
    content = serializers.CharField(
        help_text="Raw Markdown text. The API stores and returns it without rendering it to HTML."
    )

    class Meta:
        model = Comment
        fields = ["content"]

    def validate_content(self, value):
        if not value.strip():
            raise serializers.ValidationError("Comment cannot be empty.")
        return value


class CardAttachmentSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()
    uploaded_by_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = CardAttachment
        fields = [
            "id",
            "original_name",
            "content_type",
            "file_size",
            "uploaded_by_id",
            "uploaded_at",
            "download_url",
        ]
        read_only_fields = fields

    def get_download_url(self, obj):
        from django.urls import reverse

        return reverse("boards:card-attachment-download", args=[obj.pk])


class CardAttachmentUploadSerializer(serializers.Serializer):
    MAX_FILE_SIZE = 10 * 1024 * 1024
    MAX_TOTAL_SIZE = 50 * 1024 * 1024

    class MultipleFilesField(serializers.ListField):
        def get_value(self, dictionary):
            if hasattr(dictionary, "getlist"):
                values = dictionary.getlist(self.field_name)
                if values:
                    return values
            return super().get_value(dictionary)

    files = MultipleFilesField(
        child=serializers.FileField(),
        allow_empty=False,
        min_length=1,
        max_length=10,
        help_text=(
            "Select 1 to 10 files. Each file may be up to 10 MB; "
            "the combined request may be up to 50 MB."
        ),
    )

    def validate_files(self, files):
        errors = {}
        for index, uploaded_file in enumerate(files):
            if uploaded_file.size <= 0:
                errors[index] = ["The uploaded file is empty."]
            elif uploaded_file.size > self.MAX_FILE_SIZE:
                errors[index] = ["File size must not exceed 10 MB."]
        if errors:
            raise serializers.ValidationError(errors)
        if sum(uploaded_file.size for uploaded_file in files) > self.MAX_TOTAL_SIZE:
            raise serializers.ValidationError(
                "The combined file size must not exceed 50 MB."
            )
        return files


class CardSerializer(serializers.ModelSerializer):
    board_id = serializers.IntegerField(read_only=True)
    card_number = serializers.IntegerField(read_only=True)
    board_list_id = serializers.PrimaryKeyRelatedField(source="board_list", queryset=BoardList.objects.all())
    assignee_ids = serializers.PrimaryKeyRelatedField(
        source="assignees", queryset=User.objects.all(), many=True,
        required=False, default=list, write_only=True,
        help_text="List of user IDs who belong to this board. An empty list removes all assignees.",
    )
    assignees = AssigneeSummarySerializer(many=True, read_only=True)
    labels = CardLabelSerializer(many=True, read_only=True)
    label_ids = serializers.PrimaryKeyRelatedField(
        many=True, queryset=CardLabel.objects.all(), required=False, default=list, write_only=True,
    )
    story_point = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    priority = serializers.ChoiceField(choices=Card.Priority.choices, required=False, default=Card.Priority.MEDIUM)
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        help_text="Raw Markdown text. The API stores and returns it without rendering it to HTML.",
    )
    is_archived = serializers.BooleanField(required=False, default=False)
    is_completed = serializers.BooleanField(required=False, default=False)
    due_date = serializers.DateTimeField(required=False, allow_null=True, default=None)
    position = serializers.IntegerField(min_value=0, required=False)
    sprint_number = serializers.IntegerField(
        min_value=1, required=False, help_text="Defaults to this board's current sprint number."
    )
    checklist = serializers.SerializerMethodField()
    attachments = CardAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = Card
        fields = [
            "id", "board_id", "card_number", "board_list_id", "title", "description", "priority",
            "assignees", "assignee_ids", "labels", "label_ids", "sprint_number", "story_point",
            "position", "due_date", "is_completed", "completed_at", "is_archived", "checklist", "attachments", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "board_id", "card_number", "assignees", "completed_at", "created_at", "updated_at"]

    @extend_schema_field(CardChecklistSerializer)
    def get_checklist(self, obj):
        try:
            return CardChecklistSerializer(obj.checklist).data
        except CardChecklist.DoesNotExist:
            return None

    def validate(self, attrs):
        board = self.context["board"]
        if self.instance is None and "sprint_number" not in attrs:
            attrs["sprint_number"] = board.current_sprint_number
        board_list = attrs.get("board_list", getattr(self.instance, "board_list", None))
        if board_list is None or board_list.board_id != board.pk:
            raise serializers.ValidationError({"board_list_id": "Choose a list from this board."})
        labels = attrs.get("label_ids", [])
        if any(label.board_id != board.pk for label in labels):
            raise serializers.ValidationError({"label_ids": "Choose labels from this board."})
        if len({label.pk for label in labels}) != len(labels):
            raise serializers.ValidationError({"label_ids": "Duplicate labels are not allowed."})
        assignees = attrs.get("assignees")
        if assignees is not None:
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
                    {"assignee_ids": "Every assignee must belong to this board."}
                )
        sprint_number = attrs.get("sprint_number")
        if sprint_number is not None and sprint_number < 1:
            raise serializers.ValidationError({"sprint_number": "Sprint number must be positive."})
        return attrs

    def create(self, validated_data):
        labels = validated_data.pop("label_ids", [])
        assignees = validated_data.pop("assignees", [])
        is_completed = validated_data.pop("is_completed", False)
        validated_data["is_completed"] = is_completed
        validated_data["completed_at"] = timezone.now() if is_completed else None
        card = Card.objects.create(**validated_data)
        card.labels.set(labels)
        card.assignees.set(assignees)
        return card

    def update(self, instance, validated_data):
        labels = validated_data.pop("label_ids", serializers.empty)
        assignees = validated_data.pop("assignees", serializers.empty)
        is_completed = validated_data.get("is_completed", instance.is_completed)
        validated_data["is_completed"] = is_completed
        validated_data["completed_at"] = (
            instance.completed_at or timezone.now() if is_completed else None
        )
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        if labels is not serializers.empty:
            instance.labels.set(labels)
        if assignees is not serializers.empty:
            instance.assignees.set(assignees)
        return instance
