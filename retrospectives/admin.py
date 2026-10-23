
from django.contrib import admin

from .models import (
    Retrospective,
    RetrospectiveList,
    RetrospectiveEntry,
    RetrospectiveReaction,
)


@admin.register(Retrospective)
class RetrospectiveAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "board",
        "user",
        "sprint_number",
        "title",
        "created_at",
        "updated_at",
    )
    search_fields = (
        "board__name",
        "title",
        "user__phone_number",
        "user__email",
    )
    list_filter = ("sprint_number", "created_at")
    ordering = ("-created_at",)


@admin.register(RetrospectiveList)
class RetrospectiveListAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "retrospective",
        "position",
        "color",
        "is_archived",
    )
    search_fields = ("name", "retrospective__title", "retrospective__board__name")
    list_filter = ("is_archived",)
    ordering = ("retrospective", "position", "id")


@admin.register(RetrospectiveEntry)
class RetrospectiveEntryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "retrospective_list",
        "created_by_user",
        "assigned_to_user",
        "is_completed",
        "position",
        "created_at",
    )
    search_fields = (
        "content",
        "retrospective_list__name",
        "created_by_user__phone_number",
        "assigned_to_user__phone_number",
    )
    list_filter = ("is_completed",)
    ordering = ("retrospective_list", "position", "id")


@admin.register(RetrospectiveReaction)
class RetrospectiveReactionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "entry",
        "user",
        "reaction",
        "created_at",
        "updated_at",
    )
    search_fields = (
        "entry__content",
        "user__phone_number",
        "user__email",
    )
    list_filter = ("reaction", "created_at")
    ordering = ("-updated_at",)