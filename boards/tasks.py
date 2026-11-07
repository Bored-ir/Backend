from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from celery import shared_task

from boards.models import CardReminder, Notification
from boards.services.notification_service import notify_user


@shared_task
def send_due_card_reminders():
    now = timezone.now()
    sent_count = 0
    with transaction.atomic():
        reminders = (
            CardReminder.objects.select_for_update()
            .filter(status=CardReminder.Status.PENDING, is_enabled=True, remind_at__lte=now)
            .select_related("user", "card__board_list__board")
            .order_by("remind_at", "id")
            [:500]
        )
        for reminder in reminders:
            card = reminder.card
            if (
                card.assignee_id != reminder.user_id
                or card.due_date is None
                or card.due_date <= now
                or card.completed_at is not None
                or card.is_archived
            ):
                reminder.status = CardReminder.Status.CANCELLED
                reminder.save(update_fields=["status"])
                continue

            board = card.board_list.board
            due_at = timezone.localtime(card.due_date).strftime("%Y-%m-%d %H:%M")
            notification = notify_user(
                recipient=reminder.user,
                notification_type=Notification.Type.CARD_REMINDER,
                title="Card deadline is approaching",
                message=f"{card.title} in {board.name} is due on {due_at}.",
                board=board,
                card=card,
            )
            reminder.status = CardReminder.Status.SENT
            reminder.sent_at = now
            reminder.save(update_fields=["status", "sent_at"])
            if notification:
                sent_count += 1
    return sent_count


@shared_task
def purge_expired_notifications():
    now = timezone.now()
    read_cutoff = now - timedelta(days=30)
    unread_cutoff = now - timedelta(days=90)
    deleted_count, _ = Notification.objects.filter(
        Q(read_at__lte=read_cutoff)
        | Q(read_at__isnull=True, created_at__lte=unread_cutoff)
    ).delete()
    return deleted_count
