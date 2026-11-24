from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from celery import shared_task

from boards.models import Board, CardReminder, Notification
from boards.services.notification_service import notify_user
from boards.models import Card
from boards.services.embedding_service import create_card_embedding
import logging

logger = logging.getLogger(__name__)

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
                not card.assignees.filter(pk=reminder.user_id).exists()
                or card.due_date is None
                or card.due_date <= now
                or card.is_completed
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


@shared_task
def advance_expired_board_sprints():
    """Synchronize each board's current sprint from its fixed sprint-one start."""
    now = timezone.now()
    advanced = 0
    for board in Board.objects.filter(is_archived=False).only(
        "id", "sprint_duration_days", "sprint_started_at", "current_sprint_number"
    ).iterator():
        if board.sprint_duration_days <= 0:
            continue
        duration = timedelta(days=board.sprint_duration_days)
        elapsed = now - board.sprint_started_at
        elapsed_sprints = max(int(elapsed.total_seconds() // duration.total_seconds()), 0)
        calculated_sprint_number = elapsed_sprints + 1
        if calculated_sprint_number == board.current_sprint_number:
            continue
        updated = Board.objects.filter(
            pk=board.pk,
            sprint_started_at=board.sprint_started_at,
            current_sprint_number=board.current_sprint_number,
        ).update(current_sprint_number=calculated_sprint_number)
        if updated and calculated_sprint_number > board.current_sprint_number:
            advanced += calculated_sprint_number - board.current_sprint_number
    return advanced





@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 5},
)
def generate_card_embedding_task(self, card_id):
    logger.info(
        "[CARD EMBEDDING] Celery task started. "
        "card_id=%s task_id=%s retry=%s",
        card_id,
        self.request.id,
        self.request.retries,
    )

    try:
        card = Card.objects.get(pk=card_id)

        logger.info(
            "[CARD EMBEDDING] Card loaded. "
            "card_id=%s title=%r description_length=%s",
            card.id,
            card.title,
            len(card.description or ""),
        )

        embedding = create_card_embedding(card)

        logger.info(
            "[CARD EMBEDDING] Embedding saved successfully. "
            "card_id=%s dimensions=%s created_at=%s",
            card_id,
            len(embedding.embedding),
            embedding.created_at,
        )

        return {
            "card_id": card_id,
            "embedding_created": embedding.created_at.isoformat(),
            "dimensions": len(embedding.embedding),
            "status": "success",
        }

    except Exception:
        logger.exception(
            "[CARD EMBEDDING] Task failed. "
            "card_id=%s task_id=%s",
            card_id,
            self.request.id,
        )
        raise

