from boards.models import Notification, NotificationPreference


def get_card_reminder_days(user_id):
    return NotificationPreference.objects.filter(user_id=user_id).values_list(
        "card_reminder_days_before", flat=True,
    ).first() or 1


def notify_user(*, recipient, notification_type, title, message, actor=None,
                board=None, invitation=None, card=None):
    """Create an in-app notification, avoiding self-notifications."""
    if recipient is None or (actor is not None and recipient.pk == actor.pk):
        return None
    return Notification.objects.create(
        recipient=recipient,
        notification_type=notification_type,
        title=title,
        message=message,
        actor=actor,
        board=board,
        invitation=invitation,
        card=card,
    )
