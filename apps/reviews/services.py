from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.notifications import notify
from apps.bookings.models import BookingStatus

from .models import Review


class ReviewError(Exception):
    pass


def eligibility(booking, user):
    """Return (True, '') if the user may review this booking, else (False, reason)."""
    if booking.customer_id != getattr(user, "id", None):
        return False, "Only the customer of this booking can review it."
    if booking.status != BookingStatus.COMPLETED:
        return False, "A review can be written only after the job is completed."
    if Review.objects.filter(booking=booking).exists():
        return False, "You have already reviewed this booking."
    window = settings.SERVISURE["REVIEW_WINDOW_DAYS"]
    if booking.completed_at and timezone.now() - booking.completed_at > timedelta(days=window):
        return False, f"Reviews can be written within {window} days of completion."
    return True, ""


def submit_review(booking, user, *, rating, comment, arrived_on_time, price_as_agreed):
    ok, reason = eligibility(booking, user)
    if not ok:
        raise ReviewError(reason)
    try:
        with transaction.atomic():
            review = Review.objects.create(
                booking=booking, customer=user, worker=booking.worker, rating=rating, comment=comment,
                arrived_on_time=arrived_on_time, price_as_agreed=price_as_agreed,
            )
            notify(booking.worker.user, f"New {rating}★ review for booking {booking.reference}.", "/reviews/received/")
            worker_id = booking.worker_id

            def _recalc():
                from apps.trust_engine.services import recalculate

                recalculate(worker_id, trigger="review")

            transaction.on_commit(_recalc)
    except IntegrityError:
        # Two simultaneous submissions: the unique constraint on booking keeps exactly one.
        raise ReviewError("You have already reviewed this booking.")
    return review
