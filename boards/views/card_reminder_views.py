from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import BoardMember, Card, CardReminder, NotificationPreference
from boards.serializers.reminder_serializers import (
    CardReminderSettingsSerializer,
    CardReminderUpdateSerializer,
    NotificationPreferenceSerializer,
)
from boards.services.notification_service import get_card_reminder_days


def _get_assigned_card(request, card_id):
    try:
        card = Card.objects.select_related("assignee", "board_list__board").get(pk=card_id)
    except Card.DoesNotExist:
        return None, Response({"detail": "Card not found."}, status=status.HTTP_404_NOT_FOUND)

    board = card.board_list.board
    can_access = board.owner_id == request.user.pk or BoardMember.objects.filter(
        board=board, user=request.user
    ).exists()
    if not can_access:
        return None, Response({"detail": "Card not found."}, status=status.HTTP_404_NOT_FOUND)
    if card.assignee_id != request.user.pk:
        return None, Response(
            {"detail": "Only the assigned user can manage this reminder."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if card.due_date is None:
        return None, Response(
            {"detail": "Set a due date on the card before configuring a reminder."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if card.completed_at is not None or card.is_archived:
        return None, Response(
            {"detail": "Completed or archived cards cannot have reminders."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return card, None


def _ensure_default_reminder(card, user):
    preference, _ = NotificationPreference.objects.get_or_create(user=user)
    if not preference.card_reminders_enabled:
        return
    reminders = CardReminder.objects.filter(card=card, user=user)
    if reminders.filter(status__in=[CardReminder.Status.PENDING, CardReminder.Status.SENT]).exists():
        return
    if card.due_date <= timezone.now():
        return
    now = timezone.now()
    days_before_due = get_card_reminder_days(user.pk)
    remind_at = max(card.due_date - timedelta(days=days_before_due), now)
    CardReminder.objects.create(
        card=card,
        user=user,
        remind_at=remind_at,
        days_before_due=days_before_due,
        is_default=True,
    )


@extend_schema(
    methods=["GET"], tags=["Card Reminders"], summary="Get your card reminder settings",
    responses={200: CardReminderSettingsSerializer(many=True), 400: None, 403: None, 404: None},
)
@extend_schema(
    methods=["PUT"], tags=["Card Reminders"], summary="Set days before the deadline for a reminder",
    request=CardReminderUpdateSerializer,
    responses={200: CardReminderSettingsSerializer(many=True), 400: None, 403: None, 404: None},
)
@extend_schema(
    methods=["DELETE"], tags=["Card Reminders"], summary="Reset to the default one-day reminder",
    responses={200: CardReminderSettingsSerializer(many=True), 400: None, 403: None, 404: None},
)
@api_view(["GET", "PUT", "DELETE"])
@permission_classes([IsAuthenticated])
def card_reminder_settings(request, card_id):
    card, error = _get_assigned_card(request, card_id)
    if error:
        return error
    if card.due_date <= timezone.now():
        return Response({"detail": "A reminder requires a future due date."}, status=400)

    reminders = CardReminder.objects.filter(card=card, user=request.user)
    if request.method == "GET":
        with transaction.atomic():
            _ensure_default_reminder(card, request.user)
        # A card-specific reminder overrides its default reminder, including
        # when the custom reminder is disabled and therefore cancelled.
        reminders = reminders.order_by("is_default", "-created_at")[:1]
        return Response(CardReminderSettingsSerializer(reminders, many=True).data)

    if request.method == "DELETE":
        with transaction.atomic():
            reminders.filter(status__in=[
                CardReminder.Status.PENDING, CardReminder.Status.SENT,
            ]).update(
                status=CardReminder.Status.CANCELLED
            )
            days_before_due = get_card_reminder_days(request.user.pk)
            remind_at = max(card.due_date - timedelta(days=days_before_due), timezone.now())
            CardReminder.objects.create(
                card=card,
                user=request.user,
                remind_at=remind_at,
                days_before_due=days_before_due,
                is_default=True,
            )
            current = CardReminder.objects.filter(
                card=card, user=request.user, is_default=True,
                status=CardReminder.Status.PENDING,
            ).order_by("-created_at")[:1]
        return Response(CardReminderSettingsSerializer(current, many=True).data)

    serializer = CardReminderUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    settings = serializer.validated_data
    current = reminders.filter(is_default=False).order_by("-created_at").first()
    days_before_due = settings.get(
        "days_before_due",
        current.days_before_due if current and current.days_before_due else get_card_reminder_days(request.user.pk),
    )
    is_enabled = settings.get("is_enabled", current.is_enabled if current else True)
    if not is_enabled:
        with transaction.atomic():
            reminders.filter(is_default=False).update(
                status=CardReminder.Status.CANCELLED, is_enabled=False,
            )
            if current is None:
                current = CardReminder(card=card, user=request.user, is_default=False)
            current.days_before_due = days_before_due
            current.is_enabled = False
            current.remind_at = max(card.due_date - timedelta(days=days_before_due), timezone.now())
            current.status = CardReminder.Status.CANCELLED
            current.sent_at = None
            current.save()
        return Response(CardReminderSettingsSerializer([current], many=True).data)
    remind_at = max(
        card.due_date - timedelta(days=days_before_due),
        timezone.now(),
    )
    with transaction.atomic():
        reminders.filter(status__in=[
            CardReminder.Status.PENDING, CardReminder.Status.SENT,
        ]).update(
            status=CardReminder.Status.CANCELLED
        )
        custom = reminders.filter(is_default=False).order_by("-created_at").first()
        if custom is None:
            custom = CardReminder(card=card, user=request.user, is_default=False)
        custom.days_before_due = days_before_due
        custom.is_enabled = True
        custom.remind_at = remind_at
        custom.status = CardReminder.Status.PENDING
        custom.sent_at = None
        custom.save()
    return Response(CardReminderSettingsSerializer([custom], many=True).data)


@extend_schema(
    methods=["GET"], tags=["Card Reminders"], summary="Get your default card reminder preference",
    responses={200: NotificationPreferenceSerializer},
)
@extend_schema(
    methods=["PUT"], tags=["Card Reminders"], summary="Set your default reminder lead time",
    request=NotificationPreferenceSerializer,
    responses={200: NotificationPreferenceSerializer, 400: None},
)
@api_view(["GET", "PUT"])
@permission_classes([IsAuthenticated])
def card_reminder_preference(request):
    preference, _ = NotificationPreference.objects.get_or_create(user=request.user)
    if request.method == "GET":
        return Response(NotificationPreferenceSerializer(preference).data)

    serializer = NotificationPreferenceSerializer(
        preference,
        data=request.data,
        partial=True,
    )
    serializer.is_valid(raise_exception=True)
    with transaction.atomic():
        preference = serializer.save()
        now = timezone.now()
        if "card_reminders_enabled" not in serializer.validated_data:
            reminders = CardReminder.objects.filter(
                user=request.user,
                is_default=True,
                status=CardReminder.Status.PENDING,
                days_before_due__isnull=False,
                card__assignee=request.user,
                card__due_date__gt=now,
                card__completed_at__isnull=True,
                card__is_archived=False,
            ).select_related("card")
            for reminder in reminders:
                reminder.days_before_due = preference.card_reminder_days_before
                reminder.remind_at = max(
                    reminder.card.due_date - timedelta(days=reminder.days_before_due), now,
                )
                reminder.save(update_fields=["days_before_due", "remind_at"])
            return Response(NotificationPreferenceSerializer(preference).data)

        # The latest global toggle overrides every prior per-card choice.
        configured_reminders = CardReminder.objects.filter(user=request.user).select_related("card")
        for reminder in configured_reminders:
            reminder.is_enabled = preference.card_reminders_enabled
            card = reminder.card
            can_send = (
                preference.card_reminders_enabled
                and card.due_date is not None
                and card.due_date > now
                and card.completed_at is None
                and not card.is_archived
            )
            if can_send:
                if reminder.is_default:
                    reminder.days_before_due = preference.card_reminder_days_before
                reminder.remind_at = max(
                    card.due_date - timedelta(days=reminder.days_before_due or preference.card_reminder_days_before),
                    now,
                )
                reminder.status = CardReminder.Status.PENDING
                reminder.sent_at = None
            elif reminder.status == CardReminder.Status.PENDING:
                reminder.status = CardReminder.Status.CANCELLED
            reminder.save(update_fields=[
                "is_enabled", "days_before_due", "remind_at", "status", "sent_at",
            ])

        if preference.card_reminders_enabled:
            cards = Card.objects.filter(
                assignee=request.user, due_date__gt=now, completed_at__isnull=True,
                is_archived=False,
            ).select_related("board_list")
            for card in cards:
                if CardReminder.objects.filter(card=card, user=request.user).exists():
                    continue
                CardReminder.objects.create(
                    card=card,
                    user=request.user,
                    is_default=True,
                    is_enabled=True,
                    days_before_due=preference.card_reminder_days_before,
                    remind_at=max(
                        card.due_date - timedelta(days=preference.card_reminder_days_before), now,
                    ),
                    status=CardReminder.Status.PENDING,
                )
        reminders = CardReminder.objects.filter(
            user=request.user,
            is_default=True,
            status=CardReminder.Status.PENDING,
            days_before_due__isnull=False,
            card__assignee=request.user,
            card__due_date__gt=now,
            card__completed_at__isnull=True,
            card__is_archived=False,
        ).select_related("card")
        for reminder in reminders:
            reminder.days_before_due = preference.card_reminder_days_before
            reminder.remind_at = max(
                reminder.card.due_date - timedelta(days=reminder.days_before_due),
                now,
            )
            reminder.save(update_fields=["days_before_due", "remind_at"])
    return Response(NotificationPreferenceSerializer(preference).data)
