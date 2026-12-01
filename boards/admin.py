from django.contrib import admin

from .models import (
    Workspace,
    Board,
    BoardMember,
    BoardInvitation,
    Notification,
    BoardList,
    DoneLabel,
    Card,
    CardAttachment,
    CardLabel,
    CardChecklist,
    ChecklistItem,
    Comment,
    CardActivity,
    BoardActivity,
    CardReminder,
    NotificationPreference,
    CardEmbedding
)


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "owner", "created_at", "is_archived")
    search_fields = ("name", "owner__phone_number", "owner__email")
    list_filter = ("is_archived",)
    ordering = ("-created_at",)


@admin.register(Board)
class BoardAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "workspace",
        "owner",
        "current_sprint_number",
        "sprint_duration_days",
        "sprint_capacity",
        "is_active",
        "is_archived",
        "is_public",
    )
    search_fields = ("name", "workspace__name", "owner__phone_number")
    list_filter = ("is_archived", "is_active", "is_public", "category")
    ordering = ("-created_at",)


@admin.register(BoardMember)
class BoardMemberAdmin(admin.ModelAdmin):
    list_display = ("id", "board", "user", "role", "joined_at")
    search_fields = ("board__name", "user__phone_number", "user__email")
    list_filter = ("role",)
    ordering = ("-joined_at",)


@admin.register(BoardInvitation)
class BoardInvitationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "board",
        "invited_by",
        "invited_user",
        "phone_number",
        "status",
        "created_at",
        "expires_at",
    )
    search_fields = (
        "board__name",
        "invited_by__phone_number",
        "invited_user__phone_number",
        "phone_number",
    )
    list_filter = ("status",)
    ordering = ("-created_at",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("id", "recipient", "notification_type", "title", "board", "card", "actor", "created_at", "read_at")
    search_fields = ("recipient__phone_number", "title", "message", "board__name", "card__title", "actor__phone_number")
    list_filter = ("notification_type", "read_at", "created_at")
    ordering = ("-created_at",)


@admin.register(BoardList)
class BoardListAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "board",
        "position",
        "color",
        "is_archived",
    )
    search_fields = ("name", "board__name")
    list_filter = ("is_archived",)
    ordering = ("board", "position", "id")


@admin.register(DoneLabel)
class DoneLabelAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "board", "created_at")
    search_fields = ("name", "board__name")
    ordering = ("board", "name", "id")


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "card_number",
        "title",
        "board",
        "board_list",
        "created_by_user",
        "assignee_names",
        "sprint_number",
        "story_point",
        "priority",
        "label_of_done",
        "due_date",
        "completed_at",
        "is_archived",
    )
    search_fields = (
        "title",
        "description",
        "created_by_user__phone_number",
        "assignees__phone_number",
        "label_of_done__name",
    )
    list_filter = (
        "sprint_number",
        "priority",
        "is_archived",
    )
    ordering = ("board_list", "position", "id")

    @admin.display(description="assignees")
    def assignee_names(self, obj):
        return ", ".join(obj.assignees.values_list("display_name", flat=True))


@admin.register(CardLabel)
class CardLabelAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "board", "created_at")
    search_fields = ("name", "board__name")
    ordering = ("board", "name", "id")


@admin.register(CardAttachment)
class CardAttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "original_name", "card", "uploaded_by", "file_size", "uploaded_at")
    search_fields = ("original_name", "card__title", "uploaded_by__phone_number")
    ordering = ("-uploaded_at", "-id")


@admin.register(CardChecklist)
class CardChecklistAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "card", "created_by_user")
    search_fields = ("title", "card__title")
    ordering = ("card", "id")


@admin.register(ChecklistItem)
class ChecklistItemAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "content",
        "checklist",
        "is_completed",
        "created_by_user",
        "completed_by_user",
    )
    search_fields = ("content", "checklist__title")
    list_filter = ("is_completed",)
    ordering = ("checklist", "position", "id")


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("id", "card", "user", "created_at", "updated_at", "deleted_at")
    search_fields = ("content", "card__title", "user__phone_number")
    list_filter = ("created_at", "deleted_at")
    ordering = ("-created_at",)


class ReadOnlyActivityAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CardActivity)
class CardActivityAdmin(ReadOnlyActivityAdmin):
    list_display = (
        "id",
        "card",
        "actor",
        "action",
        "field_name",
        "created_at",
    )
    search_fields = ("card__title", "actor__phone_number", "action", "description")
    list_filter = ("action", "created_at")
    ordering = ("-created_at",)


@admin.register(BoardActivity)
class BoardActivityAdmin(ReadOnlyActivityAdmin):
    list_display = (
        "id",
        "board",
        "actor",
        "action",
        "field_name",
        "created_at",
    )
    search_fields = ("board__name", "actor__phone_number", "action", "description")
    list_filter = ("action", "created_at")
    ordering = ("-created_at",)


@admin.register(CardReminder)
class CardReminderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "card",
        "user",
        "remind_at",
        "days_before_due",
        "is_default",
        "status",
        "sent_at",
        "created_at",
    )
    search_fields = ("card__title", "user__phone_number", "user__email")
    list_filter = ("status", "remind_at")
    ordering = ("remind_at",)


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "card_reminder_days_before", "updated_at")
    search_fields = ("user__phone_number", "user__display_name")


admin.site.register(CardEmbedding)
