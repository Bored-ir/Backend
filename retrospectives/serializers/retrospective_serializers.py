from django.contrib.auth import get_user_model
from rest_framework import serializers

from ..models import Retrospective
from .list_serializers import RetrospectiveListSerializer


class RetrospectiveSerializer(serializers.ModelSerializer):
    sprint_number = serializers.IntegerField(required=False, min_value=0)
    lists = RetrospectiveListSerializer(many=True, read_only=True)
    created_by = serializers.IntegerField(source="user_id", read_only=True)
    list_manager_ids = serializers.PrimaryKeyRelatedField(
        source="list_managers",
        many=True,
        queryset=get_user_model().objects.all(),
        required=False,
    )

    class Meta:
        model = Retrospective
        fields = [
            "id",
            "board",
            "sprint_number",
            "sprint_date",
            "title",
            "summary",
            "is_visible",
            "is_editable",
            "created_by",
            "list_manager_ids",
            "lists",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "board",
            "created_by",
            "lists",
            "created_at",
            "updated_at",
        ]
