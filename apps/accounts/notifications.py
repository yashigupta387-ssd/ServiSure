"""Small in-app notification service used by every module."""
from .models import Notification


def notify(user, message, link=""):
    """Create an unread notification for one user. Returns the Notification."""
    if user is None:
        return None
    return Notification.objects.create(user=user, message=message[:255], link=link[:200])


def notify_admins(message, link=""):
    from django.contrib.auth import get_user_model

    User = get_user_model()
    for admin in User.objects.filter(is_staff=True, is_active=True):
        notify(admin, message, link)
