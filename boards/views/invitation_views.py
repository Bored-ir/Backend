import hashlib
import secrets
from datetime import timedelta
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import Board, BoardInvitation, BoardMember, Card, Notification
from boards.services.board_member_service import get_or_create_board_member
from boards.serializers.invitation_serializers import (
    BoardMemberRoleUpdateSerializer, DetailResponseSerializer,
    InvitationCreatedSerializer, InviteLinkAcceptedSerializer,
    InviteLinkCreatedSerializer, MemberRoleResponseSerializer,
    NotificationSerializer, PhoneInvitationCreateSerializer,
)
from boards.services.notification_service import notify_user
from boards.services.activity_service import ActivityService


def _unassign_member_from_board_cards(board, member, actor):
    cards = Card.objects.filter(board=board, assignees=member).prefetch_related("assignees")
    for card in cards:
        old_names = sorted(card.assignees.values_list("display_name", flat=True))
        card.assignees.remove(member)
        new_names = sorted(card.assignees.values_list("display_name", flat=True))
        ActivityService.log_card_event(
            card=card,
            actor=actor,
            action="card.updated.assignee",
            description=(
                f"Updated assignees of card '{card.title}' because "
                f"{member.display_name} left the board."
            ),
            field_name="assignee",
            old_value=old_names,
            new_value=new_names,
            changes={"added": [], "removed": [member.display_name]},
        )


def _can_manage_board(user, board):
    return board.owner_id == user.id or BoardMember.objects.filter(
        board=board, user=user, role=BoardMember.Role.ADMIN
    ).exists()


def _get_managed_board(request, board_id):
    try:
        board = Board.objects.get(pk=board_id)
    except Board.DoesNotExist:
        return None, Response({"detail": "Board not found."}, status=404)
    if not _can_manage_board(request.user, board):
        return None, Response({"detail": "You cannot manage invitations for this board."}, status=403)
    return board, None


@extend_schema(
    tags=["Board Members"],
    summary="Update a board member's role",
    description="Change a board member's role to admin or observer. Only the board owner can assign or remove the admin role; board admins cannot change an admin's role or promote a member to admin.",
    request=BoardMemberRoleUpdateSerializer,
    responses={
        200: MemberRoleResponseSerializer,
        400: OpenApiResponse(description="The owner role cannot be changed or the request is invalid."),
        403: OpenApiResponse(description="Only the owner can assign or remove the admin role."),
        404: OpenApiResponse(description="Board or member not found."),
    },
)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def update_board_member_role(request, board_id, member_id):
    board, error = _get_managed_board(request, board_id)
    if error:
        return error
    if board.owner_id == member_id:
        return Response({"detail": "The board owner's role cannot be changed."}, status=400)

    serializer = BoardMemberRoleUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        member = BoardMember.objects.select_related("user").get(
            board=board, user_id=member_id,
        )
    except BoardMember.DoesNotExist:
        return Response({"detail": "Board member not found."}, status=404)

    new_role = serializer.validated_data["role"]
    if board.owner_id != request.user.id and (
        new_role == BoardMember.Role.ADMIN
        or member.role == BoardMember.Role.ADMIN
    ):
        return Response(
            {"detail": "Only the board owner can assign or remove the admin role."},
            status=403,
        )
    role_changed = member.role != new_role
    if role_changed:
        old_role = member.role
        member.role = new_role
        member.save(update_fields=["role"])
        ActivityService.log_board(
            board=board,
            actor=request.user,
            action="board.member_role_changed",
            target_type="member",
            target_id=member.user_id,
            description=(
                f"Changed {member.user.display_name}'s role "
                f"from '{old_role}' to '{new_role}'."
            ),
            field_name="role",
            old_value=old_role,
            new_value=new_role,
        )
    else:
        return Response(
            {
                "board_id": board.pk,
                "member_id": member.user_id,
                "role": member.role,
                "role_display": member.get_role_display(),
            }
        )
    notify_user(
        recipient=member.user,
        notification_type=Notification.Type.BOARD_MEMBER_ROLE_CHANGED,
        title="Your board role changed",
        message=f"Your role in {board.name} changed to {member.get_role_display()}.",
        actor=request.user,
        board=board,
    )
    return Response({
        "board_id": board.pk,
        "member_id": member.user_id,
        "role": member.role,
        "role_display": member.get_role_display(),
    })


@extend_schema(
    tags=["Board Members"],
    summary="Remove a member from a board",
    responses={
        204: OpenApiResponse(description="Member removed."),
        400: OpenApiResponse(description="The board owner cannot be removed."),
        403: OpenApiResponse(description="Permission denied."),
        404: OpenApiResponse(description="Board or member not found."),
    },
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def remove_board_member(request, board_id, member_id):

    board, error = _get_managed_board(request, board_id)
    if error:
        return error

    if member_id == board.owner_id:
        return Response(
            {"detail": "The board owner cannot be removed."},
            status=400,
        )

    with transaction.atomic():

        member = (
            BoardMember.objects.select_for_update()
            .select_related("user")
            .filter(board=board, user_id=member_id)
            .first()
        )

        if member is None:
            return Response(
                {"detail": "Board member not found."},
                status=404,
            )

        member_name = member.user.display_name

        ActivityService.log_board(
            board=board,
            actor=request.user,
            action="board.member_removed",
            target_type="member",
            target_id=member.user_id,
            description=f"Removed {member_name} from the board.",
            field_name="member",
            old_value=member_name,
        )

        _unassign_member_from_board_cards(board, member.user, request.user)
        member.delete()

    return Response(status=204)


@extend_schema(
    tags=["Board Members"],
    summary="Leave a board",
    responses={
        204: OpenApiResponse(description="Successfully left the board."),
        400: OpenApiResponse(description="Board owner cannot leave."),
        404: OpenApiResponse(description="Board or membership not found."),
    },
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def leave_board(request, board_id):

    board = Board.objects.filter(pk=board_id).first()

    if board is None:
        return Response(
            {"detail": "Board not found."},
            status=404,
        )

    if board.owner_id == request.user.id:
        return Response(
            {"detail": "The board owner cannot leave their own board."},
            status=400,
        )

    with transaction.atomic():

        membership = (
            BoardMember.objects.select_for_update()
            .filter(board=board, user=request.user)
            .first()
        )

        if membership is None:
            return Response(
                {"detail": "You are not a member of this board."},
                status=404,
            )

        ActivityService.log_board(
            board=board,
            actor=request.user,
            action="board.member_left",
            target_type="member",
            target_id=request.user.pk,
            description=f"{request.user.display_name} left the board.",
            field_name="member",
            old_value=request.user.display_name,
        )

        _unassign_member_from_board_cards(board, request.user, request.user)
        membership.delete()

    return Response(status=204)


@extend_schema(
    tags=["Invitations"],
    summary="Invite an existing user to a board by phone number",
    description=(
        "Creates a pending invitation and an in-app notification for an "
        "existing account. The invited user can accept or reject it."
    ),
    request=PhoneInvitationCreateSerializer,
    responses={
        201: InvitationCreatedSerializer,
        400: OpenApiResponse(description="Invalid phone number."),
        403: OpenApiResponse(description="Not allowed to invite to this board."),
        404: OpenApiResponse(description="Board or account not found."),
        409: OpenApiResponse(description="Already a member or already invited."),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def invite_by_phone(request, board_id):
    board, error = _get_managed_board(request, board_id)
    if error:
        return error
    serializer = PhoneInvitationCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    phone = serializer.validated_data["phone_number"].strip()
    User = get_user_model()
    try:
        invitee = User.objects.get(phone_number=phone)
    except User.DoesNotExist:
        return Response({"detail": "No account exists for this phone number."}, status=404)
    if invitee.pk == request.user.pk:
        return Response({"detail": "You cannot invite yourself."}, status=400)
    if BoardMember.objects.filter(board=board, user=invitee).exists():
        return Response({"detail": "This user is already a board member."}, status=409)
    if BoardInvitation.objects.filter(board=board, invited_user=invitee,
            status=BoardInvitation.Status.PENDING, token_hash__isnull=True).exists():
        return Response({"detail": "There is already a pending invitation."}, status=409)
    with transaction.atomic():
        invitation = BoardInvitation.objects.create(
            board=board, invited_by=request.user, invited_user=invitee,
            phone_number=phone, expires_at=timezone.now() + timedelta(days=7),
        )
        Notification.objects.create(
            recipient=invitee, notification_type=Notification.Type.BOARD_INVITATION,
            title="Board invitation", message=f"{request.user} invited you to {board.name}.",
            board=board, invitation=invitation, actor=request.user,
        )
    return Response({"invitation_id": invitation.id, "status": invitation.status}, status=201)


@extend_schema(
    tags=["Invitations"],
    summary="Create a board invite link",
    description="Creates a seven-day invite link. Only the board owner or an admin can create a link.",
    request=None,
    responses={
        201: InviteLinkCreatedSerializer,
        403: OpenApiResponse(description="Only the board owner or an admin can manage invitations."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_invite_link(request, board_id):
    board, error = _get_managed_board(request, board_id)
    if error:
        return error
    token = secrets.token_urlsafe(32)
    invitation = BoardInvitation.objects.create(
        board=board, invited_by=request.user,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=timezone.now() + timedelta(days=7),
    )
    frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip("/")
    return Response({
        "url": f"{frontend_url}/invite/{quote(token)}",
        "expires_at": invitation.expires_at,
    }, status=201)


@extend_schema(
    tags=["Invitations"],
    summary="Accept a phone invitation",
    description="Accepts a pending invitation addressed to the authenticated user. The new board role is observer.",
    request=None,
    responses={
        200: DetailResponseSerializer,
        404: OpenApiResponse(description="Invitation not found or no longer pending."),
        410: OpenApiResponse(description="Invitation has expired."),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def accept_invitation(request, invitation_id):
    with transaction.atomic():
        try:
            invitation = BoardInvitation.objects.select_for_update().get(
                pk=invitation_id, invited_user=request.user,
                token_hash__isnull=True, status=BoardInvitation.Status.PENDING,
            )
        except BoardInvitation.DoesNotExist:
            return Response({"detail": "Invitation not found or no longer pending."}, status=404)
        if invitation.expires_at and invitation.expires_at <= timezone.now():
            invitation.status = BoardInvitation.Status.EXPIRED
            invitation.save(update_fields=["status"])
            return Response({"detail": "Invitation has expired."}, status=410)
        membership, created = get_or_create_board_member(
            board=invitation.board,
            user=request.user,
            defaults={
                "role": BoardMember.Role.OBSERVER,
                "invited_by_user": invitation.invited_by,
            },
        )

    if created:
        ActivityService.log_board(
            board=invitation.board,
            actor=request.user,
            action="board.member_joined",
            target_type="member",
            target_id=request.user.pk,
            description=(
                f"{request.user.display_name} joined the board."
            ),
            new_value=request.user.display_name,
        )
        invitation.status = BoardInvitation.Status.ACCEPTED
        invitation.responded_at = timezone.now()
        invitation.save(update_fields=["status", "responded_at"])
        notify_user(
            recipient=invitation.invited_by,
            notification_type=Notification.Type.BOARD_INVITATION_ACCEPTED,
            title="Board invitation accepted",
            message=f"{request.user} accepted the invitation to {invitation.board.name}.",
            actor=request.user,
            board=invitation.board,
            invitation=invitation,
        )
    return Response({"detail": "Invitation accepted."})


@extend_schema(
    tags=["Invitations"],
    summary="Reject a phone invitation",
    description="Rejects a pending invitation addressed to the authenticated user.",
    request=None,
    responses={
        200: DetailResponseSerializer,
        404: OpenApiResponse(description="Invitation not found or no longer pending."),
        410: OpenApiResponse(description="Invitation has expired."),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reject_invitation(request, invitation_id):
    with transaction.atomic():
        try:
            invitation = BoardInvitation.objects.select_for_update().get(
                pk=invitation_id, invited_user=request.user,
                token_hash__isnull=True, status=BoardInvitation.Status.PENDING,
            )
        except BoardInvitation.DoesNotExist:
            return Response({"detail": "Invitation not found or no longer pending."}, status=404)
        if invitation.expires_at and invitation.expires_at <= timezone.now():
            invitation.status = BoardInvitation.Status.EXPIRED
            invitation.save(update_fields=["status"])
            return Response({"detail": "Invitation has expired."}, status=410)
        invitation.status = BoardInvitation.Status.REJECTED
        invitation.responded_at = timezone.now()
        invitation.save(update_fields=["status", "responded_at"])
        notify_user(
            recipient=invitation.invited_by,
            notification_type=Notification.Type.BOARD_INVITATION_REJECTED,
            title="Board invitation declined",
            message=f"{request.user} declined the invitation to {invitation.board.name}.",
            actor=request.user,
            board=invitation.board,
            invitation=invitation,
        )
    return Response({"detail": "Invitation rejected."})


@extend_schema(
    tags=["Notifications"],
    summary="List my notifications",
    description="Returns notifications for the authenticated user. Optionally filter by a notification type.",
    parameters=[OpenApiParameter("type", str, required=False, description="Notification type value.")],
    responses={
        200: NotificationSerializer(many=True),
        400: OpenApiResponse(description="Unknown notification type."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_notifications(request):
    qs = Notification.objects.filter(recipient=request.user).select_related(
        "board", "invitation", "actor", "card",
    )
    notification_type = request.query_params.get("type")
    valid_types = {choice for choice, _ in Notification.Type.choices}
    if notification_type:
        if notification_type not in valid_types:
            return Response({"detail": "Invalid notification type."}, status=400)
        qs = qs.filter(notification_type=notification_type)
    return Response(NotificationSerializer(qs, many=True).data)


@extend_schema(
    tags=["Notifications"],
    summary="Mark a notification as read",
    description="Marks one notification belonging to the authenticated user as read.",
    request=None,
    responses={
        200: DetailResponseSerializer,
        404: OpenApiResponse(description="Notification not found."),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_notification_read(request, notification_id):
    notification = Notification.objects.filter(
        pk=notification_id,
        recipient=request.user,
    ).first()
    if notification is None:
        return Response({"detail": "Notification not found."}, status=404)
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return Response({"detail": "Notification marked as read."})


@extend_schema(
    tags=["Invitations"],
    summary="Accept a board invite link",
    description="Accepts a valid, unexpired invite link for the authenticated user. The new board role is observer.",
    request=None,
    responses={
        200: InviteLinkAcceptedSerializer,
        404: OpenApiResponse(description="Invite link is invalid or already used."),
        410: OpenApiResponse(description="Invite link has expired."),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def accept_invite_link(request, token):
    digest = hashlib.sha256(token.encode()).hexdigest()
    with transaction.atomic():
        try:
            invitation = BoardInvitation.objects.select_for_update().get(
                token_hash=digest, status=BoardInvitation.Status.PENDING,
            )
        except BoardInvitation.DoesNotExist:
            return Response({"detail": "Invalid or used invite link."}, status=404)
        if invitation.expires_at and invitation.expires_at <= timezone.now():
            invitation.status = BoardInvitation.Status.EXPIRED
            invitation.save(update_fields=["status"])
            return Response({"detail": "Invite link has expired."}, status=410)
        membership, created = get_or_create_board_member(
            board=invitation.board,
            user=request.user,
            defaults={
                "role": BoardMember.Role.OBSERVER,
                "invited_by_user": invitation.invited_by,
            },
        )

    if created:
        ActivityService.log_board(
            board=invitation.board,
            actor=request.user,
            action="board.member_joined",
            target_type="member",
            target_id=request.user.pk,
            description=f"{request.user.display_name} joined the board.",
            new_value=request.user.display_name,
        )
        invitation.status = BoardInvitation.Status.ACCEPTED
        invitation.invited_user = request.user
        invitation.responded_at = timezone.now()
        invitation.save(update_fields=["status", "invited_user", "responded_at"])
        notify_user(
            recipient=invitation.invited_by,
            notification_type=Notification.Type.BOARD_INVITATION_ACCEPTED,
            title="Board invitation accepted",
            message=f"{request.user} accepted the invitation to {invitation.board.name}.",
            actor=request.user,
            board=invitation.board,
            invitation=invitation,
        )
    return Response({"detail": "Invitation accepted.", "board_id": invitation.board_id})
