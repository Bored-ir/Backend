from rest_framework import serializers

from ..models import BurndownDailyEntry


class BurndownDailyEntrySerializer(serializers.ModelSerializer):
    member_id = serializers.IntegerField(source="member.pk", read_only=True)
    member_name = serializers.CharField(source="member.display_name", read_only=True)

    class Meta:
        model = BurndownDailyEntry
        fields = ["id", "report_date", "member_id", "member_name", "estimated", "done", "description"]
        read_only_fields = fields


class BurndownDailyEntryInputSerializer(serializers.Serializer):
    report_date = serializers.DateField()
    estimated = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    done = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, max_length=10000)


class BurndownQuerySerializer(serializers.Serializer):
    sprint_number = serializers.IntegerField(min_value=1, required=False)
    member_id = serializers.IntegerField(min_value=1, required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        if attrs.get("date_from") and attrs.get("date_to") and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": "Must be on or after date_from."})
        return attrs


class BurndownAccessSerializer(serializers.Serializer):
    sprint_number = serializers.IntegerField(min_value=1)
    access_state = serializers.ChoiceField(choices=["disabled", "view_only", "editable"])
