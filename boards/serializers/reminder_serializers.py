from rest_framework import serializers

from boards.models import CardReminder
from boards.models import NotificationPreference


class CardReminderSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = CardReminder
        fields = ["id", "days_before_due", "is_enabled", "remind_at", "status", "is_default"]
        read_only_fields = fields


class CardReminderUpdateSerializer(serializers.Serializer):
    days_before_due = serializers.IntegerField(min_value=1, max_value=365, required=False)
    is_enabled = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide days_before_due or is_enabled.")
        return attrs


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = ["card_reminder_days_before", "card_reminders_enabled", "updated_at"]
        read_only_fields = ["updated_at"]

    def validate_card_reminder_days_before(self, value):
        if not 1 <= value <= 365:
            raise serializers.ValidationError("Choose between 1 and 365 days.")
        return value

    def validate(self, attrs):
        if "card_reminder_days_before" not in attrs and "card_reminders_enabled" not in attrs:
            raise serializers.ValidationError("Provide at least one reminder preference.")
        return attrs
