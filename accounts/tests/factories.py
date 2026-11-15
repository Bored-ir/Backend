
import factory
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import OTP, Profile

User = get_user_model()


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    phone_number = factory.Sequence(
        lambda n: f"0912000{n:04d}"
    )

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        return model_class.objects.create_user(*args, **kwargs)


class ProfileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Profile
        django_get_or_create = ("user",)

    user = factory.SubFactory(UserFactory)
    bio = "Test bio"
    skills = "Python, Django"


class OTPFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OTP

    destination = factory.Sequence(
        lambda n: f"0913000{n:04d}"
    )
    code = "123456"
    purpose = "registration"
    is_verified = False
    is_used = False
    verified_at = None

    expires_at = factory.LazyFunction(
        lambda: timezone.now() + timedelta(minutes=5)
    )
