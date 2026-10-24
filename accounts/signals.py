from django.db.models.signals import post_save
from django.dispatch import receiver
from accounts.models import User, Profile


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """
    Signal handler to automatically create a profile when a new user is created.
    
    Args:
        sender: The model class that sent the signal (User)
        instance: The actual instance being saved
        created: Boolean indicating if a new object was created
        **kwargs: Additional keyword arguments
    """
    if created:
        Profile.objects.get_or_create(user=instance)
