from rest_framework import serializers

from boards.models import CardReminder
from boards.models import NotificationPreference


class CardReminderSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = CardReminder
        fields = ["id", "days_before_due", "remind_at", "status", "is_default"]
        read_only_fields = fields


class CardReminderUpdateSerializer(serializers.Serializer):
    days_before_due = serializers.IntegerField(min_value=1, max_value=365)


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = ["card_reminder_days_before", "updated_at"]
        read_only_fields = ["updated_at"]

    def validate_card_reminder_days_before(self, value):
        if not 1 <= value <= 365:
            raise serializers.ValidationError("Choose between 1 and 365 days.")
        return value
