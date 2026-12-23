from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.decorators import customer_required
from apps.accounts.notifications import notify_admins
from apps.bookings.models import Booking

from .forms import ComplaintForm
from .models import Complaint, ComplaintStatus


@customer_required
def my_complaints(request):
    complaints = Complaint.objects.filter(raised_by=request.user).select_related("booking__worker__user", "booking__category")
    return render(request, "complaints/list.html", {"complaints": complaints})


@customer_required
def create(request, booking_pk):
    booking = get_object_or_404(Booking.objects.select_related("worker__user", "category"),
                                pk=booking_pk, customer=request.user)
    if booking.accepted_at is None:
        messages.error(request, "A complaint can be raised only for a booking the provider had accepted.")
        return redirect(booking.get_absolute_url())
    if Complaint.objects.filter(booking=booking, raised_by=request.user,
                                status__in=[ComplaintStatus.OPEN, ComplaintStatus.UNDER_REVIEW]).exists():
        messages.info(request, "You already have an open complaint for this booking.")
        return redirect(booking.get_absolute_url())
    form = ComplaintForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        complaint = form.save(commit=False)
        complaint.booking = booking
        complaint.raised_by = request.user
        complaint.save()
        notify_admins(f"New complaint #{complaint.pk} on booking {booking.reference}.",
                      f"/admin-dashboard/complaints/{complaint.pk}/")
        messages.success(request, "Your complaint has been registered. An administrator will review it; "
                                  "it affects the provider's score only if it is upheld.")
        return redirect("complaints:detail", pk=complaint.pk)
    return render(request, "complaints/create.html", {"form": form, "booking": booking})


@login_required
def detail(request, pk):
    qs = Complaint.objects.select_related("booking__worker__user", "booking__category", "raised_by", "resolved_by")
    if not request.user.is_staff:
        qs = qs.filter(Q(raised_by=request.user))
    complaint = get_object_or_404(qs, pk=pk)
    return render(request, "complaints/detail.html", {"complaint": complaint})
