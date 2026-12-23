from collections import Counter
import json
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required, customer_required, worker_required
from apps.accounts.models import Role
from apps.accounts.notifications import notify
from apps.bookings.models import Booking, BookingStatus
from apps.complaints.forms import ResolveForm
from apps.complaints.models import Complaint, ComplaintStatus
from apps.complaints.services import ComplaintError, update_status
from apps.recommendations.engine import Context, recommend
from apps.reviews.models import Review
from apps.services.models import ServiceArea, ServiceCategory
from apps.trust_engine import calculator
from apps.trust_engine.services import breakdown
from apps.workers.models import VerificationStatus, WorkerProfile

from .flags import collect_flags


def landing(request):
    user = request.user if request.user.is_authenticated else None
    area = user.locality if user and user.locality_id else None
    recs = recommend(Context(area=area, customer=user), limit=6)
    stats = {
        "workers": WorkerProfile.objects.listed().count(),
        "completed": Booking.objects.filter(status=BookingStatus.COMPLETED).count(),
        "areas": ServiceArea.objects.filter(is_active=True).count(),
        "reviews": Review.objects.filter(is_visible=True).count(),
    }
    return render(request, "landing/index.html", {
        "categories": ServiceCategory.objects.filter(is_active=True),
        "areas": ServiceArea.objects.filter(is_active=True),
        "recommendations": recs,
        "stats": stats,
        "weights": [(calculator.LABELS[k], int(w * 100)) for k, w in calculator.WEIGHTS.items()],
    })


def trust_explained(request):
    return render(request, "landing/trust_score.html", {
        "weights": [(k, calculator.LABELS[k], int(w * 100)) for k, w in calculator.WEIGHTS.items()],
        "min_jobs": calculator.MIN_JOBS,
        "prior_mean": calculator.PRIOR_MEAN,
        "prior_weight": calculator.PRIOR_WEIGHT,
    })


@customer_required
def customer(request):
    user = request.user
    recs = recommend(Context(area=user.locality, customer=user), limit=6)
    bookings = Booking.objects.filter(customer=user).select_related("worker__user", "category", "area")
    counts = dict(bookings.values_list("status").annotate(n=Count("id")).values_list("status", "n"))
    awaiting_review = bookings.filter(
        status=BookingStatus.COMPLETED, review__isnull=True, completed_at__gte=timezone.now() - timedelta(days=30)
    )[:3]
    return render(request, "customer/dashboard.html", {
        "recommendations": recs,
        "recent_bookings": bookings[:5],
        "awaiting_review": awaiting_review,
        "counts": {
            "active": sum(counts.get(s, 0) for s in (BookingStatus.PENDING, BookingStatus.ACCEPTED, BookingStatus.IN_PROGRESS)),
            "completed": counts.get(BookingStatus.COMPLETED, 0),
            "total": sum(counts.values()),
        },
        "categories": ServiceCategory.objects.filter(is_active=True),
        "areas": ServiceArea.objects.filter(is_active=True),
        "notifications": user.notifications.all()[:6],
    })


@worker_required
def worker(request):
    profile, _ = WorkerProfile.objects.select_related("user").get_or_create(user=request.user)
    bookings = profile.bookings.select_related("customer", "category", "area")
    history = list(profile.trust_history.exclude(score__isnull=True).order_by("created_at").values("created_at", "score")[:60])
    return render(request, "worker/dashboard.html", {
        "worker": profile,
        "completion": profile.profile_completion(),
        "completion_items": profile.completion_items(),
        "trust": breakdown(profile),
        "pending": bookings.filter(status=BookingStatus.PENDING).order_by("scheduled_at"),
        "active": bookings.filter(status__in=[BookingStatus.ACCEPTED, BookingStatus.IN_PROGRESS]).order_by("scheduled_at"),
        "completed": bookings.filter(status=BookingStatus.COMPLETED).order_by("-completed_at")[:5],
        "reviews": profile.reviews.filter(is_visible=True).select_related("customer")[:4],
        "history_json": json.dumps([{"t": h["created_at"].strftime("%d %b %Y"), "s": float(h["score"])} for h in history]),
        "is_listed": profile.is_listed,
    })


@worker_required
@require_POST
def toggle_availability(request):
    profile = get_object_or_404(WorkerProfile, user=request.user)
    profile.is_available = not profile.is_available
    profile.save(update_fields=["is_available", "updated_at"])
    messages.success(request, "You are now accepting new requests." if profile.is_available
                     else "You are now marked unavailable; customers cannot send new requests.")
    return redirect("dashboard:worker")


@admin_required
def admin(request):
    User = get_user_model()
    status_counts = dict(Booking.objects.values_list("status").annotate(n=Count("id")).values_list("status", "n"))
    since = (timezone.now() - timedelta(days=365)).replace(day=1)
    # Group by local month in Python: database month truncation with time zones needs MySQL's
    # time-zone tables, which are often not loaded (especially on Windows).
    monthly = Counter(timezone.localtime(c).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                      for c in Booking.objects.filter(created_at__gte=since).values_list("created_at", flat=True))
    monthly = [{"m": m, "n": monthly[m]} for m in sorted(monthly)]
    by_category = (Booking.objects.values("category__name").annotate(n=Count("id")).order_by("-n")[:8])
    score_bands = {"0–49": 0, "50–69": 0, "70–84": 0, "85–100": 0, "Not enough data": 0}
    for s in WorkerProfile.objects.values_list("trust_score", flat=True):
        if s is None:
            score_bands["Not enough data"] += 1
        elif s < 50:
            score_bands["0–49"] += 1
        elif s < 70:
            score_bands["50–69"] += 1
        elif s < 85:
            score_bands["70–84"] += 1
        else:
            score_bands["85–100"] += 1
    charts = {
        "status": {"labels": [l for _, l in BookingStatus.choices],
                   "data": [status_counts.get(v, 0) for v, _ in BookingStatus.choices]},
        "monthly": {"labels": [r["m"].strftime("%b %Y") for r in monthly if r["m"]],
                    "data": [r["n"] for r in monthly if r["m"]]},
        "category": {"labels": [r["category__name"] for r in by_category], "data": [r["n"] for r in by_category]},
        "scores": {"labels": list(score_bands), "data": list(score_bands.values())},
    }
    return render(request, "admin/dashboard.html", {
        "totals": {
            "customers": User.objects.filter(roles__role=Role.CUSTOMER).distinct().count(),
            "workers": WorkerProfile.objects.count(),
            "bookings": sum(status_counts.values()),
            "completed": status_counts.get(BookingStatus.COMPLETED, 0),
            "pending": status_counts.get(BookingStatus.PENDING, 0),
            "open_complaints": Complaint.objects.filter(status__in=[ComplaintStatus.OPEN, ComplaintStatus.UNDER_REVIEW]).count(),
        },
        "charts_json": json.dumps(charts),
        "verification_requests": WorkerProfile.objects.filter(verification_status=VerificationStatus.PENDING)
                                                     .select_related("user").order_by("verification_requested_at"),
        "complaints": Complaint.objects.filter(status__in=[ComplaintStatus.OPEN, ComplaintStatus.UNDER_REVIEW])
                                       .select_related("booking__worker__user", "raised_by")[:10],
        "flags": collect_flags(),
        "top_workers": WorkerProfile.objects.filter(trust_score__isnull=False).select_related("user").order_by("-trust_score")[:5],
        "categories": ServiceCategory.objects.annotate(n=Count("worker_services")).order_by("display_order", "name"),
    })


@admin_required
@require_POST
def verification_decision(request, pk):
    worker = get_object_or_404(WorkerProfile, pk=pk)
    decision = request.POST.get("decision")
    if decision == "approve":
        worker.verification_status = VerificationStatus.VERIFIED
        worker.verification_note = ""
        notify(worker.user, "Your profile has been verified. A Verified badge now appears on your profile.", "/worker/")
        messages.success(request, f"{worker.display_name} is now verified.")
    elif decision == "reject":
        worker.verification_status = VerificationStatus.REJECTED
        worker.verification_note = (request.POST.get("note") or "").strip()[:255]
        notify(worker.user, "Your verification request was not approved. "
               + (worker.verification_note or "Please upload a clearer document."), "/workers/me/verification/")
        messages.info(request, f"Verification of {worker.display_name} rejected.")
    else:
        messages.error(request, "Unknown decision.")
        return redirect("dashboard:admin")
    worker.save(update_fields=["verification_status", "verification_note", "updated_at"])
    return redirect("dashboard:admin")


@admin_required
def admin_complaint(request, pk):
    complaint = get_object_or_404(
        Complaint.objects.select_related("booking__worker__user", "booking__customer", "booking__category", "raised_by"), pk=pk
    )
    form = ResolveForm(request.POST or None, initial={"notes": complaint.admin_notes})
    if request.method == "POST" and form.is_valid():
        try:
            update_status(complaint.pk, form.cleaned_data["status"], request.user, form.cleaned_data["notes"])
        except ComplaintError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"Complaint #{complaint.pk} updated.")
            return redirect("dashboard:admin")
    return render(request, "admin/complaint.html", {
        "complaint": complaint, "form": form,
        "events": complaint.booking.events.select_related("actor"),
        "worker_trust": breakdown(complaint.booking.worker),
    })


@admin_required
def admin_complaints(request):
    status = request.GET.get("status", "")
    qs = Complaint.objects.select_related("booking__worker__user", "raised_by")
    if status in ComplaintStatus.values:
        qs = qs.filter(status=status)
    return render(request, "admin/complaints.html", {
        "complaints": qs[:100], "status": status, "statuses": ComplaintStatus.choices,
    })
