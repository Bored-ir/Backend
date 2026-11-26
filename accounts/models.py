from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, phone_number, password=None, **extra_fields):
        if not phone_number:
            raise ValueError("The phone number must be set.")

        phone_number = phone_number.strip()

        email = extra_fields.get("email")
        if email:
            extra_fields["email"] = self.normalize_email(email)

        user = self.model(
            phone_number=phone_number,
            **extra_fields,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, phone_number, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(phone_number, password, **extra_fields)


class User(AbstractUser):
    username = None

    display_name = models.CharField(max_length=50)
    phone_number = models.CharField(
        max_length=11,
        unique=True,
    )
    email = models.EmailField(
        unique=True,
        null=True,
        blank=True,
    )
    is_email_verified = models.BooleanField(default=False)
    is_phone_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "phone_number"
    REQUIRED_FIELDS = ["display_name"]

    objects = UserManager()

    def __str__(self):
        return self.display_name or self.phone_number


class Profile(models.Model):
    THEME_CHOICES = [
        ("theme_1", "Theme 1"),
        ("theme_2", "Theme 2"),
        ("theme_3", "Theme 3"),
    ]
    THEME_MODE_CHOICES = [
        ("light", "Light"),
        ("dark", "Dark"),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile",
        primary_key=True,
    )
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True)
    bio = models.TextField(blank=True)
    skills = models.TextField(blank=True)
    resume = models.FileField(
        upload_to="resumes/",
        null=True,
        blank=True,
    )
    theme = models.CharField(
        max_length=10,
        choices=THEME_CHOICES,
        default="theme_1",
    )
    theme_mode = models.CharField(
        max_length=5,
        choices=THEME_MODE_CHOICES,
        default="light",
    )

    def __str__(self):
        return f"Profile: {self.user}"


class OTP(models.Model):
    PURPOSE_CHOICES = (
        ("registration", "Registration"),
        ("login", "Login"),
        ("email_verification", "Email Verification"),
        ("phone_verification", "Phone Verification"),
        ("password_reset", "Password Reset"),
        ("forgot_password", "Forgot Password"),
    )

    destination = models.CharField(max_length=255)
    code = models.CharField(max_length=255)
    purpose = models.CharField(max_length=30, choices=PURPOSE_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempt_count = models.PositiveIntegerField(default=0)

    is_verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.destination} - {self.purpose} - {self.created_at}"
