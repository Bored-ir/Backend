from datetime import timedelta

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from boards.models import Card, CardReminder, Comment, Notification, NotificationPreference
from boards.services.notification_service import notify_user


def _schedule_time(due_date, days_before_due):
    return max(due_date - timedelta(days=days_before_due), timezone.now())


@receiver(pre_save, sender=Card)
def remember_card_notification_fields(sender, instance, **kwargs):
    if not instance.pk:
        instance._notification_previous = None
        return
    instance._notification_previous = sender.objects.filter(pk=instance.pk).values(
        "assignee_id", "due_date", "completed_at", "is_archived",
    ).first()


@receiver(post_save, sender=Card)
def notify_card_assignment_and_sync_reminders(sender, instance, created, raw=False, **kwargs):
    if raw:
        return

    previous = getattr(instance, "_notification_previous", None)
    old_assignee_id = previous["assignee_id"] if previous else None
    assignment_changed = instance.assignee_id != old_assignee_id
    due_date_changed = created or (previous and instance.due_date != previous["due_date"])
    access_or_due_changed = created or assignment_changed or due_date_changed
    reminders = CardReminder.objects.filter(card=instance)

    if assignment_changed and old_assignee_id:
        reminders.filter(user_id=old_assignee_id, status=CardReminder.Status.PENDING).update(
            status=CardReminder.Status.CANCELLED
        )

    if instance.assignee_id and assignment_changed:
        board = instance.board_list.board
        notify_user(
            recipient=instance.assignee,
            notification_type=Notification.Type.CARD_ASSIGNED,
            title="Card assigned to you",
            message=f"{instance.title} was assigned to you in {board.name}.",
            board=board,
            card=instance,
        )

    if not instance.assignee_id or not instance.due_date or instance.completed_at or instance.is_archived:
        reminders.filter(status=CardReminder.Status.PENDING).update(
            status=CardReminder.Status.CANCELLED
        )
        return
    preference, _ = NotificationPreference.objects.get_or_create(user_id=instance.assignee_id)
    custom_reminder = reminders.filter(
        user_id=instance.assignee_id, is_default=False,
    ).order_by("-created_at").first()
    if custom_reminder and not custom_reminder.is_enabled:
        reminders.filter(
            user_id=instance.assignee_id, is_default=True,
            status=CardReminder.Status.PENDING,
        ).update(status=CardReminder.Status.CANCELLED)
        return
    if instance.due_date <= timezone.now():
        reminders.filter(status=CardReminder.Status.PENDING).update(
            status=CardReminder.Status.CANCELLED
        )
        return

    if not access_or_due_changed:
        return

    if due_date_changed or assignment_changed:
        reminders.filter(
            user_id=instance.assignee_id,
            status__in=[CardReminder.Status.PENDING, CardReminder.Status.SENT],
            days_before_due__isnull=False,
        ).update(
            status=CardReminder.Status.PENDING,
            sent_at=None,
        )

    configured = list(reminders.filter(
        user_id=instance.assignee_id,
        status=CardReminder.Status.PENDING,
        days_before_due__isnull=False,
        is_enabled=True,
    ).order_by("-is_default", "-created_at"))
    if configured:
        for reminder in configured:
            reminder.remind_at = _schedule_time(instance.due_date, reminder.days_before_due)
            reminder.save(update_fields=["remind_at"])
        # A user-configured reminder replaces the default one-day reminder.
        custom_exists = any(not reminder.is_default for reminder in configured)
        if custom_exists:
            reminders.filter(
                user_id=instance.assignee_id,
                is_default=True,
                status=CardReminder.Status.PENDING,
            ).update(status=CardReminder.Status.CANCELLED)
        return

    if not preference.card_reminders_enabled:
        reminders.filter(user_id=instance.assignee_id, is_default=True,
                         status=CardReminder.Status.PENDING).update(
            status=CardReminder.Status.CANCELLED, is_enabled=False,
        )
        return

    if instance.due_date <= timezone.now():
        return

    default_reminder = reminders.filter(
        user_id=instance.assignee_id, is_default=True,
    ).order_by("-created_at").first()
    days_before_due = preference.card_reminder_days_before
    defaults = {
        "remind_at": _schedule_time(instance.due_date, days_before_due),
        "days_before_due": days_before_due,
        "status": CardReminder.Status.PENDING,
        "is_enabled": True,
        "sent_at": None,
    }
    if default_reminder:
        for field, value in defaults.items():
            setattr(default_reminder, field, value)
        default_reminder.save(update_fields=list(defaults))
        reminders.filter(
            user_id=instance.assignee_id,
            is_default=True,
            status=CardReminder.Status.PENDING,
        ).exclude(pk=default_reminder.pk).update(status=CardReminder.Status.CANCELLED)
    else:
        CardReminder.objects.create(
            card=instance,
            user=instance.assignee,
            is_default=True,
            **defaults,
        )


@receiver(post_save, sender=Comment)
def notify_assignee_about_card_comment(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    card = instance.card
    if card.assignee_id is None or card.assignee_id == instance.user_id:
        return
    board = card.board_list.board
    notify_user(
        recipient=card.assignee,
        notification_type=Notification.Type.CARD_COMMENT,
        title="New comment on your assigned card",
        message=f"{instance.user.display_name} commented on {card.title} in {board.name}.",
        actor=instance.user,
        board=board,
        card=card,
    )
