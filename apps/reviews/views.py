from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.decorators import customer_required, worker_required
from apps.bookings.models import Booking
from apps.workers.models import WorkerProfile

from .forms import ReviewForm
from .services import ReviewError, eligibility, submit_review


@customer_required
def create(request, booking_pk):
    booking = get_object_or_404(Booking.objects.select_related("worker__user", "category"),
                                pk=booking_pk, customer=request.user)
    ok, reason = eligibility(booking, request.user)
    if not ok:
        messages.error(request, reason)
        return redirect(booking.get_absolute_url())
    form = ReviewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            submit_review(booking, request.user, **form.cleaned_data)
        except ReviewError as exc:
            messages.error(request, str(exc))
            return redirect(booking.get_absolute_url())
        messages.success(request, "Thank you! Your review has been published and the provider's Trust Score updated.")
        return redirect(booking.worker.get_absolute_url())
    return render(request, "reviews/create.html", {"form": form, "booking": booking})


@worker_required
def received(request):
    worker = get_object_or_404(WorkerProfile, user=request.user)
    qs = worker.reviews.select_related("customer", "booking__category")
    page = Paginator(qs, 10).get_page(request.GET.get("page"))
    return render(request, "reviews/received.html", {"page": page, "worker": worker})


@customer_required
def written(request):
    qs = request.user.reviews_written.select_related("worker__user", "booking__category")
    page = Paginator(qs, 10).get_page(request.GET.get("page"))
    return render(request, "reviews/written.html", {"page": page})
