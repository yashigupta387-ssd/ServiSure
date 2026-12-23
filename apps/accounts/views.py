from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .context_processors import active_view
from .forms import EmailLoginForm, ProfileForm, RegistrationForm
from .models import Role


def _ensure_worker_profile(user):
    from apps.workers.models import WorkerProfile

    WorkerProfile.objects.get_or_create(user=user)


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:home")
    initial_role = request.GET.get("role") if request.GET.get("role") in (Role.CUSTOMER, Role.WORKER) else Role.CUSTOMER
    form = RegistrationForm(request.POST or None, initial={"role": initial_role})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            role = form.cleaned_data["role"]
            user.add_role(role)
            if role == Role.WORKER:
                _ensure_worker_profile(user)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        request.session["active_view"] = role
        if role == Role.WORKER:
            messages.success(request, "Welcome to ServiSure! Complete your profile so customers can find you.")
            return redirect("workers:edit_profile")
        messages.success(request, f"Welcome to ServiSure, {user.first_name}!")
        return redirect("dashboard:customer")
    return render(request, "accounts/register.html", {"form": form})


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailLoginForm
    redirect_authenticated_user = True


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        messages.success(self.request, "Your password has been changed.")
        return super().form_valid(form)


@login_required
def home(request):
    """Send each user to the dashboard of the role they are using."""
    view = active_view(request)
    if view == Role.ADMIN:
        return redirect("dashboard:admin")
    if view == Role.WORKER:
        return redirect("dashboard:worker")
    return redirect("dashboard:customer")


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your profile details have been saved.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {
        "form": form,
        "has_customer": request.user.has_role(Role.CUSTOMER),
        "has_worker": request.user.has_role(Role.WORKER),
    })


@login_required
@require_POST
def add_role(request, role):
    if role not in (Role.CUSTOMER, Role.WORKER):
        raise Http404
    request.user.add_role(role)
    request.session["active_view"] = role
    if role == Role.WORKER:
        _ensure_worker_profile(request.user)
        messages.success(request, "You are now also a service provider. Complete your profile to appear in search.")
        return redirect("workers:edit_profile")
    messages.success(request, "You can now book services as a customer with the same account.")
    return redirect("dashboard:customer")


@login_required
@require_POST
def switch_view(request, role):
    if not request.user.has_role(role):
        raise Http404
    request.session["active_view"] = role
    return redirect("accounts:home")


@login_required
def notifications(request):
    qs = request.user.notifications.all()
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "accounts/notifications.html", {"page": page})


@login_required
@require_POST
def notifications_mark_all(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    messages.success(request, "All notifications marked as read.")
    return redirect("accounts:notifications")


@login_required
def notification_open(request, pk):
    note = get_object_or_404(request.user.notifications, pk=pk)
    if not note.is_read:
        note.is_read = True
        note.save(update_fields=["is_read"])
    target = note.link or reverse_lazy("accounts:notifications")
    if not url_has_allowed_host_and_scheme(str(target), allowed_hosts={request.get_host()}):
        target = reverse_lazy("accounts:notifications")
    return redirect(target)
