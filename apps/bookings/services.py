from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts.notifications import notify

from .models import Booking, BookingEvent, BookingStatus


class BookingError(Exception):
    pass


SLOT_GAP = timedelta(minutes=90)  # minimum gap between two confirmed jobs of the same provider


def slot_problems(worker, area, scheduled_at):
    """Reasons a provider cannot take a job in this locality at this time (empty list if it is fine)."""
    problems = []
    if area is not None and not worker.service_areas.filter(area=area).exists():
        problems.append("This provider does not serve that locality.")
    if scheduled_at is not None:
        local = timezone.localtime(scheduled_at)
        if worker.working_day_numbers and not worker.works_on(local):
            problems.append(f"{worker.user.get_full_name()} does not work on {local:%A}s. "
                            f"Working days: {', '.join(worker.working_day_names)}.")
        clash = Booking.objects.filter(
            worker=worker, status__in=[BookingStatus.ACCEPTED, BookingStatus.IN_PROGRESS],
            scheduled_at__gt=scheduled_at - SLOT_GAP, scheduled_at__lt=scheduled_at + SLOT_GAP,
        ).exists()
        if clash:
            problems.append("This provider already has a confirmed job close to that time. Please choose another slot.")
    return problems


def create_booking(customer, worker, *, category, area, scheduled_at, address, description):
    """Create a Pending booking request, log the event and notify the worker."""
    if worker.user_id == customer.pk:
        raise BookingError("You cannot book your own services.")
    if not worker.is_available:
        raise BookingError("This provider is not accepting new requests at the moment.")
    if not worker.services.filter(category=category).exists():
        raise BookingError("This provider does not offer that service.")
    problems = slot_problems(worker, area, scheduled_at)
    if problems:
        raise BookingError(problems[0])
    with transaction.atomic():
        booking = Booking.objects.create(
            customer=customer, worker=worker, category=category, area=area, scheduled_at=scheduled_at,
            address=address, description=description, quoted_price=worker.price_for(category),
            status=BookingStatus.PENDING,
        )
        BookingEvent.objects.create(booking=booking, from_status="", to_status=BookingStatus.PENDING, actor=customer,
                                    note="Booking requested")
        notify(worker.user, f"New booking request {booking.reference} for {category.name} in {area.name}.",
               booking.get_absolute_url())
    return booking
