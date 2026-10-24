from pathlib import Path

from rest_framework import serializers


class ResumeUpdateSerializer(serializers.Serializer):
    resume = serializers.FileField(
        required=True,
        allow_empty_file=False,
        help_text="Choose a PDF, DOC, or DOCX file from your computer.",
    )

    def validate_resume(self, value):
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError(
                "Resume size must not exceed 10MB."
            )

        allowed_extensions = {".pdf", ".doc", ".docx"}
        extension = Path(value.name).suffix.lower()

        if extension not in allowed_extensions:
            raise serializers.ValidationError(
                "Allowed resume extensions are PDF, DOC, and DOCX."
            )

        return value


class ResumeResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()
    filename = serializers.CharField()