from datetime import date

from django.test import SimpleTestCase

from burndown.serializers.burndown_serializers import (
    BurndownAccessSerializer,
    BurndownDailyEntryInputSerializer,
    BurndownQuerySerializer,
)


class BurndownSerializerTests(SimpleTestCase):
    def test_daily_entry_accepts_partial_values(self):
        serializer = BurndownDailyEntryInputSerializer(data={"report_date": "2026-11-18", "estimated": 5})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["report_date"], date(2026, 11, 18))
        self.assertEqual(serializer.validated_data["estimated"], 5)

    def test_daily_entry_rejects_negative_values(self):
        serializer = BurndownDailyEntryInputSerializer(data={"report_date": "2026-11-18", "done": -1})
        self.assertFalse(serializer.is_valid())

    def test_query_rejects_reversed_date_range(self):
        serializer = BurndownQuerySerializer(data={"date_from": "2026-11-19", "date_to": "2026-11-18"})
        self.assertFalse(serializer.is_valid())
        self.assertIn("date_to", serializer.errors)

    def test_access_serializer_only_accepts_supported_states(self):
        for state in ("disabled", "view_only", "editable"):
            serializer = BurndownAccessSerializer(
                data={"sprint_number": 1, "access_state": state}
            )
            self.assertTrue(serializer.is_valid(), serializer.errors)
        invalid = BurndownAccessSerializer(
            data={"sprint_number": 1, "access_state": "private"}
        )
        self.assertFalse(invalid.is_valid())
