from rest_framework import serializers


class PhoneInvitationCreateSerializer(serializers.Serializer):
    phone_number = serializers.RegexField(
        regex=r"^09\d{9}$",
        max_length=11,
        help_text="Use the same phone-number format stored on the account.",
    )


class BoardMemberRoleUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=("admin", "observer"))


class NotificationSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    notification_type = serializers.CharField(read_only=True)
    title = serializers.CharField(read_only=True)
    message = serializers.CharField(read_only=True)
    board_id = serializers.IntegerField(read_only=True, allow_null=True)
    board_name = serializers.CharField(source="board.name", read_only=True, allow_null=True)
    invitation_id = serializers.IntegerField(read_only=True, allow_null=True)
    card_id = serializers.IntegerField(read_only=True, allow_null=True)
    card_title = serializers.CharField(source="card.title", read_only=True, allow_null=True)
    actor_id = serializers.IntegerField(read_only=True, allow_null=True)
    actor_name = serializers.CharField(source="actor.display_name", read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)
    read_at = serializers.DateTimeField(read_only=True)


class InvitationCreatedSerializer(serializers.Serializer):
    invitation_id = serializers.IntegerField(read_only=True)
    status = serializers.CharField(read_only=True)


class InviteLinkCreatedSerializer(serializers.Serializer):
    url = serializers.URLField(read_only=True)
    expires_at = serializers.DateTimeField(read_only=True)


class MemberRoleResponseSerializer(serializers.Serializer):
    board_id = serializers.IntegerField(read_only=True)
    member_id = serializers.IntegerField(read_only=True)
    role = serializers.CharField(read_only=True)
    role_display = serializers.CharField(read_only=True)


class DetailResponseSerializer(serializers.Serializer):
    detail = serializers.CharField(read_only=True)


class InviteLinkAcceptedSerializer(DetailResponseSerializer):
    board_id = serializers.IntegerField(read_only=True)
