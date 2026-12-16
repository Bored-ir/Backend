from datetime import timedelta

from django.db import transaction
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from boards.models import (
    Board,
    BoardList,
    BoardMember,
    Card,
    CardAttachment,
    CardChecklist,
    CardLabel,
    CardReminder,
    ChecklistItem,
    Comment,
    DoneLabel,
    Notification,
    NotificationPreference,
)
from boards.services.notification_service import notify_user

from django.db import transaction
from boards.tasks import generate_card_embedding_task

import logging

logger = logging.getLogger(__name__)


def _invalidate_board_api_cache(sender, instance, **kwargs):
    from boards.services.board_cache import BoardCache

    if isinstance(instance, Board):
        board_id = instance.pk
        owner_id = instance.owner_id
        transaction.on_commit(lambda: BoardCache.invalidate_board(board_id))
        transaction.on_commit(lambda: BoardCache.invalidate_owned_boards(owner_id))
        return
    if isinstance(instance, BoardMember):
        board_id = instance.board_id
    elif isinstance(instance, (BoardList, CardLabel, DoneLabel, Card)):
        board_id = instance.board_id
    elif isinstance(instance, (CardAttachment, CardChecklist, Comment)):
        board_id = Card.objects.filter(pk=instance.card_id).values_list(
            "board_id", flat=True
        ).first()
    elif isinstance(instance, ChecklistItem):
        board_id = CardChecklist.objects.filter(pk=instance.checklist_id).values_list(
            "card__board_id", flat=True
        ).first()
    else:
        return
    if board_id is not None:
        transaction.on_commit(lambda: BoardCache.invalidate_board(board_id))


for _cache_model in (
    Board,
    BoardMember,
    BoardList,
    DoneLabel,
    Card,
    CardAttachment,
    CardChecklist,
    ChecklistItem,
    Comment,
    CardLabel,
):
    post_save.connect(
        _invalidate_board_api_cache,
        sender=_cache_model,
        dispatch_uid=f"boards.api_cache.save.{_cache_model.__name__}",
    )
    post_delete.connect(
        _invalidate_board_api_cache,
        sender=_cache_model,
        dispatch_uid=f"boards.api_cache.delete.{_cache_model.__name__}",
    )


@receiver(m2m_changed, sender=Card.assignees.through)
@receiver(m2m_changed, sender=Card.labels.through)
@receiver(m2m_changed, sender=Board.favorite_by.through)
def invalidate_board_api_cache_m2m(sender, instance, action, reverse, pk_set, **kwargs):
    if not action.startswith("post_"):
        return
    if isinstance(instance, Card):
        _invalidate_board_api_cache(sender, instance)
    elif isinstance(instance, CardLabel):
        _invalidate_board_api_cache(sender, instance)
    elif reverse and sender is Card.assignees.through and pk_set:
        for board_id in Card.objects.filter(pk__in=pk_set).values_list(
            "board_id", flat=True
        ).distinct():
            from boards.services.board_cache import BoardCache

            transaction.on_commit(lambda board_id=board_id: BoardCache.invalidate_board(board_id))

@receiver(post_delete, sender=CardAttachment)
def delete_card_attachment_file(sender, instance, **kwargs):
    if not instance.file:
        return
    storage = instance.file.storage
    file_name = instance.file.name
    transaction.on_commit(lambda: storage.delete(file_name))


def _schedule_time(due_date, days_before_due):
    return max(due_date - timedelta(days=days_before_due), timezone.now())


@receiver(pre_save, sender=Card)
def remember_card_notification_fields(sender, instance, **kwargs):
    if not instance.pk:
        instance._notification_previous = None
        return
    instance._notification_previous = sender.objects.filter(pk=instance.pk).values(
        "due_date", "completed_at", "is_completed", "is_archived",
    ).first()


@receiver(post_save, sender=Card)
def notify_card_assignment_and_sync_reminders(sender, instance, created, raw=False, **kwargs):
    if raw:
        return

    previous = getattr(instance, "_notification_previous", None)
    due_date_changed = created or (previous and instance.due_date != previous["due_date"])
    completion_changed = created or (previous and instance.is_completed != previous["is_completed"])
    archive_changed = created or (previous and instance.is_archived != previous["is_archived"])
    reminders = CardReminder.objects.filter(card=instance)

    if not instance.due_date or instance.is_completed or instance.is_archived:
        reminders.filter(status=CardReminder.Status.PENDING).update(
            status=CardReminder.Status.CANCELLED
        )
        return
    if instance.due_date <= timezone.now():
        reminders.filter(status=CardReminder.Status.PENDING).update(
            status=CardReminder.Status.CANCELLED
        )
        return

    if not (due_date_changed or completion_changed or archive_changed):
        return

    for user_id in instance.assignees.values_list("pk", flat=True):
        _sync_assignee_reminder(
            instance,
            user_id,
            reset_sent=bool(due_date_changed),
        )


def _sync_assignee_reminder(card, user_id, reset_sent=False):
    reminders = CardReminder.objects.filter(card=card, user_id=user_id)
    if (
        card.due_date is None
        or card.due_date <= timezone.now()
        or card.is_completed
        or card.is_archived
    ):
        reminders.filter(status=CardReminder.Status.PENDING).update(
            status=CardReminder.Status.CANCELLED
        )
        return

    preference, _ = NotificationPreference.objects.get_or_create(user_id=user_id)
    custom = reminders.filter(is_default=False).order_by("-created_at").first()
    if custom and not custom.is_enabled:
        reminders.filter(is_default=True, status=CardReminder.Status.PENDING).update(
            status=CardReminder.Status.CANCELLED
        )
        return

    if reset_sent:
        reminders.filter(
            status__in=[CardReminder.Status.PENDING, CardReminder.Status.SENT],
            days_before_due__isnull=False,
        ).update(status=CardReminder.Status.PENDING, sent_at=None)

    configured = list(reminders.filter(
        status=CardReminder.Status.PENDING,
        days_before_due__isnull=False,
        is_enabled=True,
    ).order_by("-is_default", "-created_at"))
    if configured:
        for reminder in configured:
            reminder.remind_at = _schedule_time(card.due_date, reminder.days_before_due)
            reminder.save(update_fields=["remind_at"])
        if any(not reminder.is_default for reminder in configured):
            reminders.filter(is_default=True, status=CardReminder.Status.PENDING).update(
                status=CardReminder.Status.CANCELLED
            )
        return

    if not preference.card_reminders_enabled:
        reminders.filter(is_default=True, status=CardReminder.Status.PENDING).update(
            status=CardReminder.Status.CANCELLED, is_enabled=False,
        )
        return

    days_before_due = preference.card_reminder_days_before
    defaults = {
        "remind_at": _schedule_time(card.due_date, days_before_due),
        "days_before_due": days_before_due,
        "status": CardReminder.Status.PENDING,
        "is_enabled": True,
        "sent_at": None,
    }
    default_reminder = reminders.filter(is_default=True).order_by("-created_at").first()
    if default_reminder:
        for field, value in defaults.items():
            setattr(default_reminder, field, value)
        default_reminder.save(update_fields=list(defaults))
        reminders.filter(is_default=True, status=CardReminder.Status.PENDING).exclude(
            pk=default_reminder.pk
        ).update(status=CardReminder.Status.CANCELLED)
    else:
        CardReminder.objects.create(
            card=card,
            user_id=user_id,
            is_default=True,
            **defaults,
        )


@receiver(m2m_changed, sender=Card.assignees.through)
def notify_and_sync_card_assignees(sender, instance, action, reverse, model, pk_set, **kwargs):
    if reverse or not isinstance(instance, Card):
        return
    if action == "pre_clear":
        instance._assignees_before_clear = set(instance.assignees.values_list("pk", flat=True))
        return
    if action in {"post_remove", "post_clear"}:
        removed_ids = pk_set or getattr(instance, "_assignees_before_clear", set())
        CardReminder.objects.filter(
            card=instance,
            user_id__in=removed_ids,
            status=CardReminder.Status.PENDING,
        ).update(status=CardReminder.Status.CANCELLED)
        return
    if action != "post_add" or not pk_set:
        return

    board = instance.board_list.board
    for user in model.objects.filter(pk__in=pk_set):
        notify_user(
            recipient=user,
            notification_type=Notification.Type.CARD_ASSIGNED,
            title="Card assigned to you",
            message=f"{instance.title} was assigned to you in {board.name}.",
            board=board,
            card=instance,
        )
        _sync_assignee_reminder(instance, user.pk)


@receiver(post_save, sender=Comment)
def notify_assignee_about_card_comment(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    card = instance.card
    board = card.board_list.board
    for assignee in card.assignees.exclude(pk=instance.user_id):
        notify_user(
            recipient=assignee,
            notification_type=Notification.Type.CARD_COMMENT,
            title="New comment on your assigned card",
            message=f"{instance.user.display_name} commented on {card.title} in {board.name}.",
            actor=instance.user,
            board=board,
            card=card,
        )
        
        

@receiver(pre_save, sender=Card)
def remember_card_embedding_fields(sender, instance, **kwargs):
    if not instance.pk:
        instance._embedding_previous = None
        logger.debug("[CARD EMBEDDING] New card detected.")
        return

    instance._embedding_previous = (
        sender.objects
        .filter(pk=instance.pk)
        .values("title", "description")
        .first()
    )


@receiver(post_save, sender=Card)
def generate_embedding_when_card_changes(
    sender,
    instance,
    created,
    raw=False,
    update_fields=None,
    **kwargs,
):
    if raw:
        logger.info(
            "Skipping embedding for raw save",
            extra={"event": "embedding.raw_save.skipped", "card_id": instance.pk},
        )
        return

    previous = getattr(instance, "_embedding_previous", None)

    if created:
        should_generate = True
        reason = "card_created"

    elif previous is None:
        should_generate = False
        reason = "previous_values_not_found"

    else:
        title_changed = instance.title != previous["title"]
        description_changed = (
            instance.description != previous["description"]
        )

        changed_fields = title_changed or description_changed

        if update_fields is not None:
            changed_fields = changed_fields and bool(
                {"title", "description"} & set(update_fields)
            )

        should_generate = changed_fields

        if title_changed:
            reason = "title_changed"
        elif description_changed:
            reason = "description_changed"
        else:
            reason = "no_embedding_fields_changed"

    logger.info(
        "Card embedding signal triggered",
        extra={"event": "embedding.signal", "card_id": instance.pk, "card_created": created, "should_generate": should_generate, "reason": reason},
    )

    if not should_generate:
        return

    card_id = instance.pk

    def enqueue_embedding():
        try:
            logger.info(
                "Sending embedding task",
                extra={"event": "embedding.task.sending", "card_id": card_id},
            )

            task_result = generate_card_embedding_task.delay(card_id)

            logger.info(
                "Card embedding task queued",
                extra={"event": "embedding.task.queued", "card_id": card_id, "queued_task_id": task_result.id},
            )

        except Exception:
            logger.exception(
                "Failed to enqueue embedding task",
                extra={"event": "embedding.task.enqueue_failed", "card_id": card_id},
            )
            raise

    transaction.on_commit(enqueue_embedding)
