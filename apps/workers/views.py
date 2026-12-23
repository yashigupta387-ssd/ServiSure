from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required, worker_required
from apps.accounts.models import Role
from apps.accounts.notifications import notify_admins
from apps.bookings.forms import BookingForm
from apps.recommendations.engine import Context, apply_fair_discovery, score_candidates
from apps.recommendations.explain import explain
from apps.services.models import ServiceCategory
from apps.trust_engine.services import breakdown

from .forms import SearchForm, VerificationForm, WorkerProfileForm, WorkerServiceForm
from .models import VerificationStatus, WorkerProfile, WorkerService

PAGE_SIZE = 12


def _search_queryset(data):
    qs = WorkerProfile.objects.listed().select_related("user").prefetch_related("services__category", "service_areas__area")
    category, area = data.get("category"), data.get("area")
    if category:
        qs = qs.filter(services__category=category)
    if area:
        # The selected locality or another locality in the same zone (nearby).
        qs = qs.filter(service_areas__area__zone=area.zone)
    if data.get("verified"):
        qs = qs.filter(verification_status=VerificationStatus.VERIFIED)
    if data.get("available"):
        qs = qs.filter(is_available=True)
    q = (data.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(headline__icontains=q) | Q(bio__icontains=q) | Q(user__first_name__icontains=q)
            | Q(user__last_name__icontains=q) | Q(services__category__name__icontains=q)
        )
    return qs.distinct()


def _sort(recs, sort):
    if sort == "trust":
        # Scored workers first (highest first); "Not Enough Data Yet" after them.
        recs.sort(key=lambda r: (r.worker.trust_score is not None, r.worker.trust_score or 0, r.score), reverse=True)
    elif sort == "rating":
        recs.sort(key=lambda r: (r.worker.review_count > 0, r.worker.avg_rating, r.worker.review_count), reverse=True)
    elif sort == "price":
        recs.sort(key=lambda r: (r.price, -r.score))
    elif sort == "experience":
        recs.sort(key=lambda r: (r.worker.experience_years, r.score), reverse=True)
    return recs


def search(request):
    form = SearchForm(request.GET or None)
    data = form.cleaned_data if form.is_valid() else {}
    sort = data.get("sort") or "relevance"
    workers = list(_search_queryset(data))
    user = request.user if request.user.is_authenticated else None
    ctx = Context(category=data.get("category"), area=data.get("area"), customer=user)
    if user is not None:
        workers = [w for w in workers if w.user_id != user.pk]
    recs = score_candidates(ctx, workers)
    if data.get("max_price") is not None:
        recs = [r for r in recs if r.price <= data["max_price"]]
    if sort == "relevance":
        if recs:
            head = apply_fair_discovery(recs, ctx, PAGE_SIZE)
            head_ids = {r.worker.pk for r in head}
            recs = head + [r for r in recs if r.worker.pk not in head_ids]
    else:
        _sort(recs, sort)
    page = Paginator(recs, PAGE_SIZE).get_page(request.GET.get("page"))
    for rec in page:
        rec.reason = explain(rec, ctx)
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "workers/search.html", {
        "form": form, "page": page, "total": len(recs), "ctx": ctx, "sort": sort,
        "querystring": params.urlencode(),
        "popular": ServiceCategory.objects.filter(is_active=True)[:6],
    })


def profile(request, pk):
    worker = get_object_or_404(
        WorkerProfile.objects.select_related("user").prefetch_related("services__category", "service_areas__area"), pk=pk
    )
    is_owner = request.user.is_authenticated and worker.user_id == request.user.pk
    if not worker.is_listed and not is_owner and not request.user.is_staff:
        raise Http404("This profile is not public yet.")
    reviews = worker.reviews.filter(is_visible=True).select_related("customer", "booking__category")[:10]
    can_book = request.user.is_authenticated and not is_owner and request.user.has_role(Role.CUSTOMER)
    booking_form = BookingForm(worker=worker, initial={
        "area": request.user.locality_id if request.user.is_authenticated else None,
        "category": request.GET.get("category"),
    }) if can_book else None
    history = list(worker.trust_history.exclude(score__isnull=True).order_by("created_at").values("created_at", "score")[:50])
    return render(request, "workers/profile.html", {
        "worker": worker,
        "trust": breakdown(worker),
        "reviews": reviews,
        "is_owner": is_owner,
        "can_book": can_book,
        "booking_form": booking_form,
        "history": [{"t": h["created_at"].strftime("%d %b"), "s": float(h["score"])} for h in history],
    })


def compare(request):
    raw = request.GET.getlist("ids") or request.GET.get("ids", "").split(",")
    ids = []
    for value in raw:
        for part in str(value).split(","):
            if part.strip().isdigit() and int(part) not in ids:
                ids.append(int(part))
    ids = ids[: settings.SERVISURE["MAX_COMPARE"]]
    workers = {w.pk: w for w in WorkerProfile.objects.listed().filter(pk__in=ids)
               .select_related("user").prefetch_related("services__category", "service_areas__area")}
    rows = [{"worker": workers[i], "trust": breakdown(workers[i])} for i in ids if i in workers]
    if len(rows) < 2:
        messages.info(request, "Select two or three providers from the search results to compare them.")
    return render(request, "workers/compare.html", {"rows": rows})


# ---------------------------------------------------------------------------
# Worker's own profile management
# ---------------------------------------------------------------------------
def _my_profile(request):
    profile, _ = WorkerProfile.objects.get_or_create(user=request.user)
    return profile


@worker_required
def edit_profile(request):
    worker = _my_profile(request)
    form = WorkerProfileForm(request.POST or None, request.FILES or None, instance=worker)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your profile has been saved.")
        if not worker.services.exists():
            messages.info(request, "Add at least one service with a price so customers can find you.")
            return redirect("workers:services")
        return redirect("dashboard:worker")
    return render(request, "workers/edit_profile.html", {"form": form, "worker": worker})


@worker_required
def my_services(request):
    worker = _my_profile(request)
    form = WorkerServiceForm(request.POST or None, worker=worker)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{form.cleaned_data['category']} added to your services.")
        return redirect("workers:services")
    return render(request, "workers/services.html", {
        "worker": worker, "form": form, "services": worker.services.select_related("category"),
    })


@worker_required
@require_POST
def update_service(request, pk):
    service = get_object_or_404(WorkerService, pk=pk, worker__user=request.user)
    form = WorkerServiceForm(request.POST, instance=service, worker=service.worker)
    form.fields["category"].queryset = form.fields["category"].queryset | type(service.category).objects.filter(pk=service.category_id)
    if form.is_valid():
        form.save()
        messages.success(request, "Service updated.")
    else:
        messages.error(request, "Could not update the service: " + "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("workers:services")


@worker_required
@require_POST
def delete_service(request, pk):
    service = get_object_or_404(WorkerService, pk=pk, worker__user=request.user)
    if service.worker.bookings.filter(category=service.category, status__in=["pending", "accepted", "in_progress"]).exists():
        messages.error(request, "You have open bookings for this service. Finish them before removing it.")
    else:
        service.delete()
        messages.success(request, "Service removed.")
    return redirect("workers:services")


@worker_required
def verification(request):
    worker = _my_profile(request)
    form = VerificationForm(request.POST or None, request.FILES or None, instance=worker)
    if request.method == "POST":
        if worker.verification_status == VerificationStatus.VERIFIED:
            messages.info(request, "Your profile is already verified.")
            return redirect("dashboard:worker")
        if form.is_valid():
            worker = form.save(commit=False)
            worker.verification_status = VerificationStatus.PENDING
            worker.verification_requested_at = timezone.now()
            worker.verification_note = ""
            worker.save()
            notify_admins(f"New verification request from {worker.display_name}.", "/admin-dashboard/#verification")
            messages.success(request, "Document uploaded. An administrator will review your verification request.")
            return redirect("dashboard:worker")
    return render(request, "workers/verification.html", {"form": form, "worker": worker})


@admin_required
def document(request, pk):
    """Stream a private verification document to an administrator only."""
    worker = get_object_or_404(WorkerProfile, pk=pk)
    if not worker.id_document:
        raise Http404
    return FileResponse(worker.id_document.open("rb"), as_attachment=False,
                        filename=worker.id_document.name.rsplit("/", 1)[-1])
