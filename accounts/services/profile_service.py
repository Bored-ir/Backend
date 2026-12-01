import os
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, UnidentifiedImageError

from accounts.models import Profile


class ProfileService:
    """Business logic for profiles, avatars, and resumes."""

    MAX_IMAGE_SIZE = 5 * 1024 * 1024
    MAX_RESUME_SIZE = 10 * 1024 * 1024

    ALLOWED_IMAGE_FORMATS = {
        "JPEG": "jpg",
        "PNG": "png",
        "GIF": "gif",
        "WEBP": "webp",
    }

    ALLOWED_RESUME_EXTENSIONS = {".pdf", ".doc", ".docx"}

    @staticmethod
    def get_profile(user):
        return Profile.objects.get(user=user)

    @staticmethod
    @transaction.atomic
    def update_profile(user, data):
        """Update only fields explicitly provided by the user."""

        allowed_fields = {
            "display_name",
            "bio",
            "skills",
            "theme",
            "theme_mode",
        }
        unexpected_fields = set(data.keys()) - allowed_fields

        if unexpected_fields:
            raise ValueError(
                "Unsupported profile fields: "
                + ", ".join(sorted(unexpected_fields))
            )

        profile = Profile.objects.get(user=user)
        if "display_name" in data:
            user.display_name = data["display_name"]
            user.save(update_fields=["display_name"])
        update_fields = [
            field
            for field in ("bio", "skills", "theme", "theme_mode")
            if field in data
        ]

        for field in update_fields:
            setattr(profile, field, data[field])

        if update_fields:
            profile.save(update_fields=update_fields)

        return profile

    @staticmethod
    @transaction.atomic
    def update_theme_preferences(user, data):
        """Update only explicitly supplied theme/template preferences."""
        profile = Profile.objects.select_for_update().get(user=user)
        update_fields = []
        for field in ("theme", "theme_mode"):
            if field in data:
                setattr(profile, field, data[field])
                update_fields.append(field)
        profile.save(update_fields=update_fields)
        return profile

    @classmethod
    def update_avatar_from_file(cls, user, image_file):
        """Validate and save an uploaded image file."""

        if not image_file:
            raise ValueError("Image file is required.")

        if image_file.size > cls.MAX_IMAGE_SIZE:
            raise ValueError("Image size must not exceed 5MB.")

        image_data = image_file.read()

        if not image_data:
            raise ValueError("The uploaded image is empty.")

        image_format = cls._validate_image(image_data)
        profile = Profile.objects.get(user=user)

        cls._save_avatar(
            profile=profile,
            user=user,
            image_data=image_data,
            image_format=image_format,
        )

        return profile

    @classmethod
    def _validate_image(cls, image_data):
        """Validate the actual image bytes using Pillow."""

        try:
            with Image.open(BytesIO(image_data)) as image:
                image_format = image.format
                image.verify()

            if image_format not in cls.ALLOWED_IMAGE_FORMATS:
                raise ValueError(
                    "Unsupported image format. Allowed formats: "
                    "JPEG, PNG, GIF, WEBP."
                )

            return image_format

        except ValueError:
            raise
        except (UnidentifiedImageError, OSError) as exc:
            raise ValueError(
                "The uploaded file is not a valid image or is corrupted."
            ) from exc

    @classmethod
    def _save_avatar(cls, profile, user, image_data, image_format):
        extension = cls.ALLOWED_IMAGE_FORMATS[image_format]
        filename = f"avatars/{user.pk}_avatar.{extension}"

        old_name = profile.avatar.name if profile.avatar else None
        storage = profile.avatar.storage

        with transaction.atomic():
            profile.avatar.save(
                filename,
                ContentFile(image_data),
                save=False,
            )
            profile.save(update_fields=["avatar"])

            new_name = profile.avatar.name

            if (
                old_name
                and old_name != new_name
                and storage.exists(old_name)
            ):
                storage.delete(old_name)

    @classmethod
    def update_resume(cls, user, resume_file):
        """Replace only the authenticated user's resume."""

        if not resume_file:
            raise ValueError("Resume file is required.")

        if resume_file.size > cls.MAX_RESUME_SIZE:
            raise ValueError("Resume size must not exceed 10MB.")

        extension = Path(resume_file.name).suffix.lower()

        if extension not in cls.ALLOWED_RESUME_EXTENSIONS:
            raise ValueError(
                "Unsupported resume format. Allowed formats: PDF, DOC, DOCX."
            )

        profile = Profile.objects.get(user=user)
        old_name = profile.resume.name if profile.resume else None
        storage = profile.resume.storage

        with transaction.atomic():
            profile.resume = resume_file
            profile.save(update_fields=["resume"])

            new_name = profile.resume.name

            if (
                old_name
                and old_name != new_name
                and storage.exists(old_name)
            ):
                storage.delete(old_name)

        return profile

    @staticmethod
    def delete_avatar(user):
        profile = Profile.objects.get(user=user)
        profile.avatar.delete(save=True)
        return profile

    @staticmethod
    def delete_resume(user):
        profile = Profile.objects.get(user=user)
        profile.resume.delete(save=True)
        return profile

    @staticmethod
    def _read_file(file_field, mime_types):
        """Return file bytes and metadata, or None if unavailable."""

        if not file_field:
            return None

        try:
            filename = os.path.basename(file_field.name)
            extension = Path(filename).suffix.lower()

            file_field.open("rb")
            try:
                content = file_field.read()
            finally:
                file_field.close()

            return {
                "content": content,
                "filename": filename,
                "content_type": mime_types.get(
                    extension,
                    "application/octet-stream",
                ),
            }

        except (OSError, ValueError):
            return None

    @classmethod
    def get_avatar_file(cls, profile):
        return cls._read_file(
            profile.avatar,
            {
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".png": "image/png",
                ".gif": "image/gif",
                ".webp": "image/webp",
            },
        )

    @classmethod
    def get_resume_file(cls, profile):
        return cls._read_file(
            profile.resume,
            {
                ".pdf": "application/pdf",
                ".doc": "application/msword",
                ".docx": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
            },
        )
