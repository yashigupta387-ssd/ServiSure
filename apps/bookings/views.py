from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import customer_required, worker_required
from apps.reviews.services import eligibility as review_eligibility
from apps.workers.models import WorkerProfile

from .forms import BookingForm, StatusChangeForm
from .models import Booking, BookingStatus, Side
from .services import BookingError, create_booking
from .transitions import ACTION_LABELS, TransitionError, allowed_targets, change_status, customer_can_cancel_accepted

CUSTOMER_TABS = [
    ("active", "Active", [BookingStatus.PENDING, BookingStatus.ACCEPTED, BookingStatus.IN_PROGRESS]),
    ("completed", "Completed", [BookingStatus.COMPLETED]),
    ("closed", "Cancelled / Rejected", [BookingStatus.CANCELLED, BookingStatus.REJECTED]),
    ("all", "All", None),
]
WORKER_TABS = [
    ("pending", "New requests", [BookingStatus.PENDING]),
    ("active", "Active jobs", [BookingStatus.ACCEPTED, BookingStatus.IN_PROGRESS]),
    ("completed", "Completed", [BookingStatus.COMPLETED]),
    ("closed", "Cancelled / Rejected", [BookingStatus.CANCELLED, BookingStatus.REJECTED]),
    ("all", "All", None),
]


def _tabbed(request, qs, tabs, default):
    current = request.GET.get("tab", default)
    statuses = next((s for key, _, s in tabs if key == current), None)
    if current not in {key for key, _, _ in tabs}:
        current = default
        statuses = next(s for key, _, s in tabs if key == default)
    if statuses:
        qs = qs.filter(status__in=statuses)
    return qs, current


@customer_required
def my_bookings(request):
    base = Booking.objects.filter(customer=request.user).select_related("worker__user", "category", "area")
    qs, tab = _tabbed(request, base, CUSTOMER_TABS, "active")
    page = Paginator(qs, 10).get_page(request.GET.get("page"))
    return render(request, "bookings/my_bookings.html", {"page": page, "tabs": CUSTOMER_TABS, "tab": tab})


@worker_required
def worker_requests(request):
    worker = get_object_or_404(WorkerProfile, user=request.user)
    base = worker.bookings.select_related("customer", "category", "area")
    qs, tab = _tabbed(request, base, WORKER_TABS, "pending")
    page = Paginator(qs.order_by("scheduled_at") if tab in ("pending", "active") else qs, 10).get_page(request.GET.get("page"))
    return render(request, "bookings/worker_requests.html", {"page": page, "tabs": WORKER_TABS, "tab": tab, "worker": worker})


@customer_required
def create(request, worker_pk):
    worker = get_object_or_404(WorkerProfile.objects.listed().select_related("user"), pk=worker_pk)
    if worker.user_id == request.user.pk:
        messages.error(request, "You cannot book your own services.")
        return redirect(worker.get_absolute_url())
    form = BookingForm(request.POST or None, worker=worker,
                       initial={"area": request.user.locality_id, "category": request.GET.get("category")})
    if request.method == "POST" and form.is_valid():
        try:
            booking = create_booking(request.user, worker, **form.cleaned_data)
        except BookingError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, f"Booking request {booking.reference} sent to {worker.display_name}. "
                                      "You will be notified when they respond.")
            return redirect(booking.get_absolute_url())
    return render(request, "bookings/create.html", {"form": form, "worker": worker})


def _booking_for(request, pk):
    """The booking if the user is its customer or its worker (or staff); otherwise 404 — no data leaks."""
    qs = Booking.objects.select_related("worker__user", "customer", "category", "area")
    if request.user.is_staff:
        return get_object_or_404(qs, pk=pk)
    return get_object_or_404(qs.filter(Q(customer=request.user) | Q(worker__user=request.user)), pk=pk)


@login_required
def detail(request, pk):
    booking = _booking_for(request, pk)
    side = booking.side_of(request.user)
    targets = allowed_targets(booking, side) if side else []
    actions = [{"status": t, "label": ACTION_LABELS[t]} for t in targets]
    cancel_blocked = (
        side == Side.CUSTOMER and booking.status == BookingStatus.ACCEPTED and not customer_can_cancel_accepted(booking)
    )
    can_review, review_reason = review_eligibility(booking, request.user)
    review = getattr(booking, "review", None)
    can_complain = side == Side.CUSTOMER and booking.accepted_at is not None
    return render(request, "bookings/detail.html", {
        "booking": booking,
        "side": side,
        "actions": actions,
        "cancel_blocked": cancel_blocked,
        "events": booking.events.select_related("actor"),
        "can_review": can_review,
        "review": review,
        "can_complain": can_complain,
        "complaints": booking.complaints.filter(raised_by=request.user) if side == Side.CUSTOMER else [],
        "show_contact": booking.contact_visible or side == Side.CUSTOMER,
    })


@login_required
@require_POST
def change(request, pk):
    booking = _booking_for(request, pk)
    if booking.side_of(request.user) is None:
        raise Http404
    form = StatusChangeForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please check the values you entered.")
        return redirect(booking.get_absolute_url())
    new_status = form.cleaned_data["new_status"]
    try:
        change_status(booking.pk, new_status, request.user,
                      final_price=form.cleaned_data.get("final_price"), reason=form.cleaned_data.get("reason") or "")
    except TransitionError as exc:
        messages.error(request, str(exc))
    else:
        label = dict(BookingStatus.choices).get(new_status, new_status)
        messages.success(request, f"Booking {booking.reference} is now {label}.")
    nxt = request.POST.get("next")
    if nxt and nxt.startswith("/") and not nxt.startswith("//"):
        return redirect(nxt)
    return redirect(booking.get_absolute_url())
