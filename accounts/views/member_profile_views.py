from io import BytesIO

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import Profile
from accounts.serializers import ProfileSerializer
from accounts.services.profile_service import ProfileService
from boards.models import Board, BoardMember
from boards.serializers.board_serializer import BoardSerializer


def _shared_boards(viewer, member):
    viewer_boards = Board.objects.filter(Q(owner=viewer) | Q(memberships__user=viewer))
    member_boards = Board.objects.filter(Q(owner=member) | Q(memberships__user=member))
    return (viewer_boards & member_boards).select_related("workspace", "owner").distinct()


@extend_schema(tags=["Profile"], summary="View a profile of a shared board member")
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def member_profile(request, user_id):
    User = get_user_model()
    try:
        member = User.objects.get(pk=user_id)
        profile = Profile.objects.select_related("user").get(user=member)
    except (User.DoesNotExist, Profile.DoesNotExist):
        return Response({"detail": "Member profile not found."}, status=404)
    shared = _shared_boards(request.user, member)
    if request.user.pk == member.pk or not shared.exists():
        return Response({"detail": "You do not share a board with this member."}, status=403)
    profile_data = ProfileSerializer(profile, context={"request": request}).data
    profile_data.pop("user_phone_number", None)
    from django.urls import reverse
    profile_data["avatar"] = (request.build_absolute_uri(reverse("accounts:member-avatar", args=[member.pk]))
                               if profile.avatar else None)
    profile_data["resume"] = (request.build_absolute_uri(reverse("accounts:member-resume", args=[member.pk]))
                               if profile.resume else None)
    return Response({
        "profile": profile_data,
        "shared_boards": BoardSerializer(shared, many=True).data,
    })


@extend_schema(tags=["Profile"], summary="Download a shared board member's resume")
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def member_resume(request, user_id):
    User = get_user_model()
    try:
        member = User.objects.get(pk=user_id)
        profile = Profile.objects.get(user=member)
    except (User.DoesNotExist, Profile.DoesNotExist):
        return Response({"detail": "Member profile not found."}, status=404)
    if request.user.pk == member.pk or not _shared_boards(request.user, member).exists():
        return Response({"detail": "You do not share a board with this member."}, status=403)
    file_data = ProfileService.get_resume_file(profile)
    if file_data is None:
        return Response({"detail": "Resume not found."}, status=404)
    return FileResponse(BytesIO(file_data["content"]), content_type=file_data["content_type"],
                        as_attachment=True, filename=file_data["filename"])


@extend_schema(tags=["Profile"], summary="View a shared board member's avatar")
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def member_avatar(request, user_id):
    User = get_user_model()
    try:
        member = User.objects.get(pk=user_id)
        profile = Profile.objects.get(user=member)
    except (User.DoesNotExist, Profile.DoesNotExist):
        return Response({"detail": "Member profile not found."}, status=404)
    if request.user.pk == member.pk or not _shared_boards(request.user, member).exists():
        return Response({"detail": "You do not share a board with this member."}, status=403)
    file_data = ProfileService.get_avatar_file(profile)
    if file_data is None:
        return Response({"detail": "Avatar not found."}, status=404)
    return HttpResponse(file_data["content"], content_type=file_data["content_type"])
