
from pathlib import PurePosixPath
from uuid import uuid4

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from boards.avatar_colors import AVATAR_COLOR_CHOICES, random_avatar_color


def card_attachment_upload_to(instance, filename):
    extension = PurePosixPath(filename.replace("\\", "/")).suffix[:20]
    return f"card_attachments/{instance.card_id}/{uuid4().hex}{extension}"


def board_background_upload_to(instance, filename):
    extension = PurePosixPath(filename.replace("\\", "/")).suffix[:20].lower()
    return f"board_backgrounds/{instance.pk or 'new'}/{uuid4().hex}{extension}"


class Workspace(models.Model):
    ICON_CHOICES = [(value, f"Icon {value}") for value in range(1, 21)]
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owned_workspaces",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_archived = models.BooleanField(default=False)
    icon_id = models.PositiveSmallIntegerField(default=1, choices=ICON_CHOICES)

    def __str__(self):
        return self.name


class Board(models.Model):
    ICON_CHOICES = [(value, f"Icon {value}") for value in range(1, 21)]
    COVER_IMAGE_CHOICES = [(value, f"Cover {value}") for value in range(1, 21)]
    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name="boards",
    )
    name = models.CharField(max_length=255)
    favorite_by = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="favorite_boards",
        blank=True,
    )
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owned_boards",
    )
    owner_avatar_color = models.CharField(
        max_length=7,
        choices=AVATAR_COLOR_CHOICES,
        default=random_avatar_color,
    )
    current_sprint_number = models.PositiveIntegerField(default=1)
    sprint_started_at = models.DateTimeField(default=timezone.now)
    next_card_number = models.PositiveIntegerField(default=1)
    sprint_duration_days = models.PositiveSmallIntegerField(default=14)
    sprint_capacity = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Maximum number of cards allowed in one sprint. Null means unlimited.",
    )
    category = models.CharField(max_length=100, blank=True,)
    icon_id = models.PositiveSmallIntegerField(default=1, choices=ICON_CHOICES)
    cover_image_id = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        choices=COVER_IMAGE_CHOICES,
        help_text="Optional ID of a predefined board cover image.",
    )
    background_image = models.ImageField(
        upload_to=board_background_upload_to,
        null=True,
        blank=True,
        help_text="Optional uploaded board background image.",
    )
    is_active = models.BooleanField(default=True)
    is_public = models.BooleanField(
        default=False,
        help_text="Public boards are visible to authenticated users without board membership.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_archived = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class BoardMember(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        OBSERVER = "observer", "Member"

    board = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="board_memberships",
    )
    avatar_color = models.CharField(
        max_length=7,
        choices=AVATAR_COLOR_CHOICES,
        default=random_avatar_color,
    )
    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.OBSERVER,
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    invited_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="board_invitations_sent",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["board", "user"],
                name="unique_board_member",
            )
        ]

    def __str__(self):
        return f"{self.user} - {self.board}"


class BoardInvitation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"

    board = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name="invitations",
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_board_invitations",
    )
    invited_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="received_board_invitations",
    )
    email = models.EmailField(blank=True)
    phone_number = models.CharField(
        max_length=11,
        blank=True,
    )
    token_hash = models.CharField(max_length=64, unique=True, null=True, blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    def clean(self):
        super().clean()

        if not self.invited_user_id and not self.phone_number and not self.token_hash:
            raise ValidationError("An invitation must have a user, phone number, or invite token.")

    def __str__(self):
        return f"Invitation to {self.board}"


class Notification(models.Model):
    class Type(models.TextChoices):
        BOARD_INVITATION = "board_invitation", "Board invitation"
        BOARD_INVITATION_ACCEPTED = "invitation_accepted", "Board invitation accepted"
        BOARD_INVITATION_REJECTED = "invitation_rejected", "Board invitation rejected"
        BOARD_MEMBER_ROLE_CHANGED = "member_role_changed", "Board member role changed"
        CARD_ASSIGNED = "card_assigned", "Card assigned"
        CARD_COMMENT = "card_comment", "New comment on assigned card"
        CARD_REMINDER = "card_reminder", "Card deadline reminder"
        GENERAL = "general", "General"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="notifications",
    )
    notification_type = models.CharField(
        max_length=30, choices=Type.choices, default=Type.GENERAL
    )
    title = models.CharField(max_length=150)
    message = models.TextField(blank=True)
    board = models.ForeignKey(
        Board, null=True, blank=True, on_delete=models.CASCADE,
        related_name="notifications",
    )
    invitation = models.ForeignKey(
        BoardInvitation, null=True, blank=True, on_delete=models.CASCADE,
        related_name="notifications",
    )
    card = models.ForeignKey(
        "Card", null=True, blank=True, on_delete=models.CASCADE,
        related_name="notifications",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="triggered_notifications",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class NotificationPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_preferences",
    )
    card_reminder_days_before = models.PositiveSmallIntegerField(default=1)
    card_reminders_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Notification preferences for {self.user}"


class BoardList(models.Model):
    board = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name="lists",
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    position = models.PositiveIntegerField(default=0)
    color = models.CharField(max_length=7, default="#808080")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.board.name} - {self.name}"

class DoneLabel(models.Model):
    board = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name="done_labels",
    )
    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["board", "name"],
                name="unique_done_label_per_board",
            )
        ]

    def __str__(self):
        return f"{self.board.name} - {self.name}"


class Card(models.Model):
    class Priority(models.TextChoices):
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    board_list = models.ForeignKey(
        BoardList,
        on_delete=models.CASCADE,
        related_name="cards",
    )
    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="cards")
    card_number = models.PositiveIntegerField()
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.MEDIUM,
    )
    label_of_done = models.ForeignKey(
        DoneLabel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cards",
    )
    created_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_cards",
    )
    assignees = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="assigned_cards",
    )
    labels = models.ManyToManyField("CardLabel", related_name="cards", blank=True)
    sprint_number = models.PositiveIntegerField(null=True, blank=True)
    story_point = models.PositiveIntegerField(null=True, blank=True)
    position = models.PositiveIntegerField(default=0)
    due_date = models.DateTimeField(null=True, blank=True)
    # reminder_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["board", "card_number"], name="unique_card_number_per_board"),
        ]

    def clean(self):
        super().clean()
    
        if (
            self.board_id
            and self.board_list_id
            and self.board_id != self.board_list.board_id
        ):
            raise ValidationError({
                "board_list": "The list must belong to the card's board."
            })
    
        if self.label_of_done_id and self.board_list_id:
        
            if not self.is_completed:
                raise ValidationError({
                    "label_of_done": (
                        "A done label can only be assigned to a completed card."
                    )
                })
    
            if self.label_of_done.board_id != self.board_list.board_id:
                raise ValidationError({
                    "label_of_done": (
                        "The done label must belong to the same board."
                    )
                })
    def __str__(self):
        return self.title


class CardAttachment(models.Model):
    card = models.ForeignKey(
        Card,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    file = models.FileField(upload_to=card_attachment_upload_to)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=255, blank=True)
    file_size = models.PositiveBigIntegerField()
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="card_attachments",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at", "id"]

    def __str__(self):
        return f"{self.original_name} on {self.card}"


class CardChecklist(models.Model):
    card = models.ForeignKey(
        Card,
        on_delete=models.CASCADE,
        related_name="checklists",
    )
    title = models.CharField(max_length=255)
    created_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_checklists",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
    
    
class CardEmbedding(models.Model):
    card = models.OneToOneField(
        Card,
        on_delete=models.CASCADE,
        related_name="embedding_record",
        primary_key=True,
    )

    # Stores the numerical embedding as a JSON array.
    # Example: [0.123, -0.456, 0.789, ...]
    embedding = models.JSONField()

    model_name = models.CharField(
        max_length=100,
        default="text-embedding-3-small",
    )

    # Original content used to generate the embedding.
    source_title = models.CharField(max_length=255)

    source_description = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "card_embeddings"
        verbose_name = "Card Embedding"
        verbose_name_plural = "Card Embeddings"

    def __str__(self):
        return f"Embedding for card #{self.card_id}"



class ChecklistItem(models.Model):
    checklist = models.ForeignKey(
        CardChecklist,
        on_delete=models.CASCADE,
        related_name="items",
    )
    content = models.CharField(max_length=500)
    story_point = models.PositiveIntegerField(null=True, blank=True)
    is_completed = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    created_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_checklist_items",
    )
    completed_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="completed_checklist_items",
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.content


class Comment(models.Model):
    card = models.ForeignKey(
        Card,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="card_comments",
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    def __str__(self):
        return f"Comment by {self.user} on {self.card}"


class CardLabel(models.Model):
    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="card_labels")
    name = models.CharField(max_length=100)
    color = models.CharField(max_length=7, default="#808080")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["board", "name"], name="unique_card_label_per_board"),
        ]

    def __str__(self):
        return f"{self.board.name} - {self.name}"


class ImportedCard(models.Model):
    """Staging record for a card extracted from an uploaded CSV file.

    Imported cards belong to a board but not to any board list. They hold the
    parsed CSV values (labels are stored by name so missing labels are only
    created when the card is actually transferred into a list) until an
    owner/admin moves them into a real list, at which point a ``Card`` is
    created and the staging row is removed.
    """

    board = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name="imported_cards",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_imported_cards",
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    priority = models.CharField(
        max_length=10,
        choices=Card.Priority.choices,
        default=Card.Priority.MEDIUM,
    )
    story_point = models.PositiveIntegerField(null=True, blank=True)
    due_date = models.DateTimeField(null=True, blank=True)
    label_names = models.JSONField(default=list, blank=True)
    checklist_items = models.JSONField(default=list, blank=True)
    assignees = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="assigned_imported_cards",
    )
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.title


class CardActivity(models.Model):
    card = models.ForeignKey(
        Card,
        on_delete=models.SET_NULL,
        null=True,
        related_name="activities",
    )
    card_identifier = models.PositiveBigIntegerField(null=True, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="card_activities",
    )
    action = models.CharField(max_length=100)
    field_name = models.CharField(max_length=100, blank=True)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)
    description = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True, encoder=DjangoJSONEncoder)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.card}: {self.action}"


class BoardActivity(models.Model):
    board = models.ForeignKey(
        Board,
        on_delete=models.SET_NULL,
        null=True,
        related_name="activities",
    )
    board_identifier = models.PositiveBigIntegerField(null=True, blank=True)
    target_type = models.CharField(max_length=32, blank=True)
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="board_activities",
    )
    action = models.CharField(max_length=100)
    field_name = models.CharField(max_length=100, blank=True)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)
    description = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True, encoder=DjangoJSONEncoder)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.board}: {self.action}"


class CardReminder(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        CANCELLED = "cancelled", "Cancelled"

    card = models.ForeignKey(
        Card,
        on_delete=models.CASCADE,
        related_name="reminders",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="card_reminders",
    )
    remind_at = models.DateTimeField()
    days_before_due = models.PositiveSmallIntegerField(null=True, blank=True)
    is_default = models.BooleanField(default=False)
    is_enabled = models.BooleanField(default=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["remind_at"]

    def __str__(self):
        return f"Reminder for {self.card} at {self.remind_at}"
