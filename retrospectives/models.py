from django.conf import settings
from django.db import models


class Retrospective(models.Model):
    board = models.ForeignKey(
        "boards.Board",
        on_delete=models.CASCADE,
        related_name="retrospectives",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="retrospectives",
    )
    sprint_number = models.PositiveIntegerField()
    title = models.CharField(max_length=255, blank=True)
    summary = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"{self.board.name} - Sprint {self.sprint_number} - "
            f"{self.user}"
        )



class RetrospectiveList(models.Model):
    retrospective = models.ForeignKey(
        Retrospective,
        on_delete=models.CASCADE,
        related_name="lists",
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    color = models.CharField(max_length=7, default="#808080")
    position = models.PositiveIntegerField(default=0)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["retrospective", "name"],
                name="unique_retrospective_list_name",
            )
        ]

    def __str__(self):
        return f"{self.retrospective} - {self.name}"


class RetrospectiveEntry(models.Model):
    retrospective_list = models.ForeignKey(
        RetrospectiveList,
        on_delete=models.CASCADE,
        related_name="entries",
    )
    content = models.TextField()
    created_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_retrospective_entries",
    )
    assigned_to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_retrospective_entries",
    )
    is_completed = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.retrospective_list.name}: {self.content[:50]}"

class RetrospectiveReaction(models.Model):
    class ReactionType(models.TextChoices):
        LIKE = "like", "Like"
        DISLIKE = "dislike", "Dislike"

    entry = models.ForeignKey(
        RetrospectiveEntry,
        on_delete=models.CASCADE,
        related_name="reactions",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="retrospective_reactions",
    )
    reaction = models.CharField(
        max_length=10,
        choices=ReactionType.choices,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["entry", "user"],
                name="unique_user_retrospective_reaction",
            )
        ]
