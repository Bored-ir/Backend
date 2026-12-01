
from collections.abc import Mapping

from django.contrib.auth import get_user_model
from django.utils import timezone

from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from boards.models import (
    Board,
    BoardList,
    Card,
    CardChecklist,
    CardLabel,
    DoneLabel,
)


User = get_user_model()


# =========================================================
# STRICT SERIALIZER
# =========================================================

class StrictSerializer(serializers.Serializer):
    """
    Reject fields that are not explicitly declared.
    """

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            unknown_fields = set(data.keys()) - set(self.fields.keys())

            if unknown_fields:
                raise serializers.ValidationError({
                    field: ["This field is not allowed."]
                    for field in sorted(unknown_fields)
                })

        return super().to_internal_value(data)


# =========================================================
# COMMON SERIALIZERS
# =========================================================

class UserSummarySerializer(serializers.ModelSerializer):

    class Meta:
        model = User
        fields = (
            "id",
            "display_name",
        )
        read_only_fields = fields


class DoneLabelSummarySerializer(serializers.ModelSerializer):

    class Meta:
        model = DoneLabel
        fields = (
            "id",
            "name",
        )
        read_only_fields = fields


class CardLabelSummarySerializer(serializers.ModelSerializer):

    class Meta:
        model = CardLabel
        fields = (
            "id",
            "name",
            "color",
        )
        read_only_fields = fields


# =========================================================
# BOARD LIST QUERY PARAMETERS
# =========================================================

class BoardListQuerySerializer(serializers.Serializer):
    """
    Query parameters for retrieving board lists and cards.

    Supports:
        - Normal text search.
        - Semantic search using card embeddings.
        - Priority filtering.
        - Label filtering.
        - Story point filtering.

    Semantic search is enabled using:
        use_embedding=true

    When semantic search is enabled, a non-empty search
    parameter is required.
    """

    search = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )

    use_embedding = serializers.BooleanField(
        required=False,
        default=False,
    )

    priority = serializers.ChoiceField(
        choices=Card.Priority.choices,
        required=False,
    )

    label = serializers.CharField(
        required=False,
        allow_blank=False,
        trim_whitespace=True,
    )

    story_point = serializers.IntegerField(
        required=False,
        min_value=0,
    )

    def validate(self, attrs):
        """
        Semantic search requires a non-empty search query.

        Normal search remains backward-compatible.
        """

        attrs = super().validate(attrs)

        use_embedding = attrs.get(
            "use_embedding",
            False,
        )

        search = attrs.get("search", "")

        if use_embedding and not search:
            raise serializers.ValidationError({
                "search": (
                    "A non-empty search query is required "
                    "when use_embedding=true."
                )
            })

        return attrs


# =========================================================
# BOARD STATUS QUERY PARAMETERS
# =========================================================

class BoardStatusQuerySerializer(serializers.Serializer):
    """
    Optional sprint selection.

    If sprint_number is not provided, the service calculates
    the current sprint from the board's original sprint start.
    """

    sprint_number = serializers.IntegerField(
        required=False,
        min_value=1,
    )


# =========================================================
# FILTER OPTIONS RESPONSE
# =========================================================

class PriorityOptionSerializer(serializers.Serializer):

    value = serializers.CharField()
    label = serializers.CharField()


class BoardFilterOptionsResponseSerializer(serializers.Serializer):

    board_id = serializers.IntegerField()
    board_name = serializers.CharField()

    board_category = serializers.CharField(
        allow_null=True,
        allow_blank=True,
    )

    priorities = PriorityOptionSerializer(many=True)

    labels = serializers.ListField(
        child=serializers.CharField(),
    )

    story_points = serializers.ListField(
        child=serializers.IntegerField(),
    )


# =========================================================
# BOARD STATUS RESPONSE
# =========================================================

class BoardProgressSerializer(serializers.Serializer):

    total_cards = serializers.IntegerField()
    completed_cards = serializers.IntegerField()
    percentage = serializers.FloatField()


class BoardCapacitySerializer(serializers.Serializer):

    capacity = serializers.IntegerField(allow_null=True)
    cards_in_sprint = serializers.IntegerField()
    remaining_capacity = serializers.IntegerField(allow_null=True)
    over_capacity_by = serializers.IntegerField(allow_null=True)
    percentage = serializers.FloatField(allow_null=True)


class SprintCardStatusSerializer(serializers.ModelSerializer):
    """
    Compact card information for the selected sprint.
    """

    is_completed = serializers.SerializerMethodField()
    priority_display = serializers.SerializerMethodField()

    class Meta:
        model = Card

        fields = (
            "id",
            "card_number",
            "title",
            "description",
            "sprint_number",
            "priority",
            "priority_display",
            "story_point",
            "position",
            "due_date",
            "completed_at",
            "is_completed",
            "created_at",
            "updated_at",
        )

        read_only_fields = fields

    @extend_schema_field(serializers.BooleanField())
    def get_is_completed(self, obj):
        return obj.is_completed

    @extend_schema_field(serializers.CharField())
    def get_priority_display(self, obj):
        return obj.get_priority_display()


class BoardStatusResponseSerializer(serializers.Serializer):

    # -----------------------------------------------------
    # BOARD INFORMATION
    # -----------------------------------------------------

    board_id = serializers.IntegerField()
    board_name = serializers.CharField()

    board_category = serializers.CharField(
        allow_null=True,
        allow_blank=True,
    )

    board_created_at = serializers.DateTimeField()

    # -----------------------------------------------------
    # SPRINT INFORMATION
    # -----------------------------------------------------

    sprint_number = serializers.IntegerField()

    calculated_current_sprint_number = serializers.IntegerField()

    sprint_number_source = serializers.ChoiceField(
        choices=("calculated", "query"),
    )

    selected_sprint_is_current = serializers.BooleanField()

    sprint_duration_days = serializers.IntegerField()

    board_sprint_start_at = serializers.DateTimeField()

    sprint_start_at = serializers.DateTimeField()

    days_since_sprint_start = serializers.IntegerField()

    # -----------------------------------------------------
    # SELECTED SPRINT TIMING
    # -----------------------------------------------------

    elapsed_seconds = serializers.IntegerField()
    elapsed_days = serializers.IntegerField()

    sprint_day = serializers.IntegerField()

    remaining_days = serializers.IntegerField()

    elapsed_percentage = serializers.FloatField()

    is_sprint_started = serializers.BooleanField()

    is_sprint_overdue = serializers.BooleanField()

    # -----------------------------------------------------
    # PROGRESS
    # -----------------------------------------------------

    sprint_progress = BoardProgressSerializer()

    board_progress = BoardProgressSerializer()

    # -----------------------------------------------------
    # CAPACITY
    # -----------------------------------------------------

    capacity = BoardCapacitySerializer()

    # -----------------------------------------------------
    # SELECTED SPRINT CARDS
    # -----------------------------------------------------

    sprint_cards = SprintCardStatusSerializer(
        many=True,
        read_only=True,
    )


# =========================================================
# BOARD RESPONSE
# =========================================================

class BoardSummarySerializer(serializers.ModelSerializer):

    class Meta:
        model = Board

        fields = (
            "id",
            "name",
            "category",
            "icon_id",
            "cover_image_id",
            "created_at",
            "current_sprint_number",
            "sprint_duration_days",
            "sprint_capacity",
            "is_active",
        )

        read_only_fields = fields


# =========================================================
# CARD RESPONSE
# =========================================================

class BoardCardSerializer(serializers.ModelSerializer):

    created_by_user = UserSummarySerializer(read_only=True)

    assignees = UserSummarySerializer(
        many=True,
        read_only=True,
    )

    priority_display = serializers.SerializerMethodField()

    is_completed = serializers.SerializerMethodField()

    done_label = serializers.SerializerMethodField()

    labels = serializers.SerializerMethodField()

    checklist_count = serializers.SerializerMethodField()

    checklist_items_total = serializers.SerializerMethodField()

    checklist_items_completed = serializers.SerializerMethodField()

    checklist_progress_percentage = serializers.SerializerMethodField()

    task_duration_seconds = serializers.SerializerMethodField()

    elapsed_seconds = serializers.SerializerMethodField()

    time_remaining_seconds = serializers.SerializerMethodField()

    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = Card

        fields = (
            "id",
            "card_number",
            "title",
            "description",
            "created_by_user",
            "assignees",
            "labels",
            "priority",
            "priority_display",
            "story_point",
            "sprint_number",
            "position",
            "due_date",
            "created_at",
            "updated_at",
            "completed_at",
            "is_completed",
            "done_label",
            "checklist_count",
            "checklist_items_total",
            "checklist_items_completed",
            "checklist_progress_percentage",
            "task_duration_seconds",
            "elapsed_seconds",
            "time_remaining_seconds",
            "is_overdue",
        )

        read_only_fields = fields

    # -----------------------------------------------------
    # PRIORITY
    # -----------------------------------------------------

    @extend_schema_field(serializers.CharField())
    def get_priority_display(self, obj):
        return obj.get_priority_display()

    # -----------------------------------------------------
    # COMPLETION AND DONE LABEL
    # -----------------------------------------------------

    @extend_schema_field(serializers.BooleanField())
    def get_is_completed(self, obj):
        return obj.is_completed

    @extend_schema_field(DoneLabelSummarySerializer(allow_null=True))
    def get_done_label(self, obj):

        if not obj.is_completed or not obj.label_of_done_id:
            return None

        return DoneLabelSummarySerializer(
            obj.label_of_done
        ).data

    @extend_schema_field(CardLabelSummarySerializer(many=True))
    def get_labels(self, obj):
        return CardLabelSummarySerializer(
            obj.labels.all(),
            many=True,
        ).data

    # -----------------------------------------------------
    # CHECKLIST COUNTS
    # -----------------------------------------------------

    def _get_checklists(self, obj):

        try:
            return [obj.checklist]
        except CardChecklist.DoesNotExist:
            return []

    def _get_checklist_items(self, obj):

        items = []

        for checklist in self._get_checklists(obj):
            items.extend(list(checklist.items.all()))

        return items

    @extend_schema_field(serializers.IntegerField())
    def get_checklist_count(self, obj):
        return len(self._get_checklists(obj))

    @extend_schema_field(serializers.IntegerField())
    def get_checklist_items_total(self, obj):
        return len(self._get_checklist_items(obj))

    @extend_schema_field(serializers.IntegerField())
    def get_checklist_items_completed(self, obj):

        items = self._get_checklist_items(obj)

        return sum(
            1 for item in items if item.is_completed
        )

    @extend_schema_field(serializers.FloatField())
    def get_checklist_progress_percentage(self, obj):

        items = self._get_checklist_items(obj)

        if not items:
            return 0.0

        completed = sum(
            1 for item in items if item.is_completed
        )

        return round(
            (completed / len(items)) * 100,
            2,
        )

    # -----------------------------------------------------
    # TASK TIME INFORMATION
    # -----------------------------------------------------

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_task_duration_seconds(self, obj):
        """
        Planned duration:
        due_date - created_at.
        """

        if obj.due_date is None:
            return None

        return int(
            (obj.due_date - obj.created_at).total_seconds()
        )

    @extend_schema_field(serializers.IntegerField())
    def get_elapsed_seconds(self, obj):
        """
        Time passed since card creation.
        """

        return max(
            int(
                (timezone.now() - obj.created_at).total_seconds()
            ),
            0,
        )

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_time_remaining_seconds(self, obj):
        """
        Positive: time remaining.
        Negative: overdue duration.
        None: no due date.
        """

        if obj.due_date is None:
            return None

        return int(
            (obj.due_date - timezone.now()).total_seconds()
        )

    @extend_schema_field(serializers.BooleanField())
    def get_is_overdue(self, obj):

        return (
            obj.due_date is not None
            and obj.due_date < timezone.now()
            and not obj.is_completed
        )


# =========================================================
# BOARD LIST RESPONSE
# =========================================================

class BoardListWithCardsSerializer(serializers.ModelSerializer):

    cards = BoardCardSerializer(
        source="api_cards",
        many=True,
        read_only=True,
    )

    class Meta:
        model = BoardList

        fields = (
            "id",
            "name",
            "description",
            "position",
            "color",
            "created_at",
            "updated_at",
            "cards",
        )

        read_only_fields = fields


# =========================================================
# COMPLETE BOARD RESPONSE
# =========================================================

class BoardKanbanResponseSerializer(serializers.Serializer):

    board = BoardSummarySerializer()

    lists = BoardListWithCardsSerializer(many=True)


# =========================================================
# CREATE BOARD LIST
# =========================================================

class BoardListCreateSerializer(StrictSerializer):

    name = serializers.CharField(
        max_length=255,
    )

    description = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    position = serializers.IntegerField(
        required=False,
        min_value=0,
    )

    color = serializers.CharField(
        max_length=7,
        required=False,
        allow_blank=True,
    )


# =========================================================
# UPDATE BOARD LIST
# =========================================================
class BoardListUpdateSerializer(StrictSerializer):

    name = serializers.CharField(
        max_length=255,
        required=False,
    )

    position = serializers.IntegerField(
        min_value=0,
        required=False,
    )

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Provide at least one field to update."
            )

        return attrs
