from django.conf import settings

from .models import Role


def servisure(request):
    """Values every template needs: unread notifications and the active view."""
    ctx = {"SITE_NAME": "ServiSure", "SERVISURE": settings.SERVISURE}
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        ctx["unread_count"] = user.notifications.filter(is_read=False).count()
        ctx["recent_notifications"] = list(user.notifications.all()[:5])
        ctx["active_view"] = active_view(request)
        ctx["dual_role"] = user.has_role(Role.CUSTOMER) and user.has_role(Role.WORKER)
    return ctx


def active_view(request):
    """Which dashboard a user with several roles is currently using."""
    user = request.user
    chosen = request.session.get("active_view")
    if chosen and user.has_role(chosen):
        return chosen
    if user.is_staff:
        return Role.ADMIN
    if user.has_role(Role.WORKER) and not user.has_role(Role.CUSTOMER):
        return Role.WORKER
    return Role.CUSTOMER
