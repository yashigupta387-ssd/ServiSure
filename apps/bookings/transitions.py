"""
The booking state machine (report Figure 3.6).

change_status() is the ONLY place in the code that changes a booking's status.
It checks the transition table, the role of the actor and the extra rules,
writes the BookingEvent and the notification in one transaction with a row
lock, and schedules the Trust Score recalculation after commit.
"""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.notifications import notify

from .models import Booking, BookingEvent, BookingStatus as S, Side

BOTH = "both"

ALLOWED = {
    (S.PENDING, S.ACCEPTED): Side.WORKER,
    (S.PENDING, S.REJECTED): Side.WORKER,
    (S.PENDING, S.CANCELLED): Side.CUSTOMER,
    (S.ACCEPTED, S.IN_PROGRESS): Side.WORKER,
    (S.ACCEPTED, S.CANCELLED): BOTH,
    (S.IN_PROGRESS, S.COMPLETED): Side.WORKER,
}

ACTION_LABELS = {
    S.ACCEPTED: "Accept",
    S.REJECTED: "Reject",
    S.IN_PROGRESS: "Start job",
    S.COMPLETED: "Mark completed",
    S.CANCELLED: "Cancel booking",
}


class TransitionError(Exception):
    """Raised when a status change is not allowed; the message is safe to show to the user."""


def allowed_targets(booking, side):
    """Statuses the given side may move this booking to right now (for showing buttons)."""
    targets = []
    for (src, dst), who in ALLOWED.items():
        if src == booking.status and who in (side, BOTH):
            targets.append(dst)
    return targets


def customer_can_cancel_accepted(booking, now=None):
    now = now or timezone.now()
    hours = settings.SERVISURE["CUSTOMER_CANCEL_MIN_HOURS"]
    return booking.scheduled_at - now >= timedelta(hours=hours)


def validate_rules(booking, new_status, side, final_price, reason):
    if new_status == S.COMPLETED:
        if final_price in (None, ""):
            raise TransitionError("Enter the final price charged before marking the job completed.")
        try:
            price = Decimal(str(final_price))
        except (InvalidOperation, ValueError):
            raise TransitionError("The final price must be a number.")
        if price < 0 or price > Decimal("999999.99"):
            raise TransitionError("The final price must be between 0 and 999999.99.")
        return price
    if new_status == S.CANCELLED and booking.status == S.ACCEPTED:
        if side == Side.WORKER and not reason.strip():
            raise TransitionError("Please give a reason for cancelling an accepted booking.")
        if side == Side.CUSTOMER and not customer_can_cancel_accepted(booking):
            hours = settings.SERVISURE["CUSTOMER_CANCEL_MIN_HOURS"]
            raise TransitionError(
                f"An accepted booking can be cancelled only up to {hours} hours before the scheduled time. "
                "Please contact the provider or raise a complaint if there is a problem."
            )
    return None


def _apply(booking, new_status, side, price, reason, now):
    booking.status = new_status
    if new_status == S.ACCEPTED:
        booking.accepted_at = now
    elif new_status == S.IN_PROGRESS:
        booking.started_at = now
    elif new_status == S.COMPLETED:
        booking.completed_at = now
        booking.final_price = price
    elif new_status in (S.CANCELLED, S.REJECTED):
        booking.closed_at = now
        booking.cancel_reason = reason.strip()[:255]
        if new_status == S.CANCELLED:
            booking.cancelled_by = side


MESSAGES = {
    S.ACCEPTED: "{worker} accepted your booking {ref}.",
    S.REJECTED: "{worker} could not take your booking {ref}.",
    S.IN_PROGRESS: "{worker} has started work on booking {ref}.",
    S.COMPLETED: "Booking {ref} is completed. Please rate your experience.",
}


def _notify_other_party(booking, side):
    ref = booking.reference
    link = booking.get_absolute_url()
    if booking.status == S.CANCELLED:
        if side == Side.CUSTOMER:
            notify(booking.worker.user, f"The customer cancelled booking {ref}.", link)
        else:
            notify(booking.customer, f"{booking.worker.display_name} cancelled booking {ref}.", link)
        return
    template = MESSAGES.get(booking.status)
    if template:
        notify(booking.customer, template.format(worker=booking.worker.display_name, ref=ref), link)


def change_status(booking_id, new_status, actor, *, final_price=None, reason=""):
    """Move a booking to new_status on behalf of actor, or raise TransitionError."""
    with transaction.atomic():
        booking = Booking.objects.select_for_update().select_related("worker__user", "customer").get(pk=booking_id)
        side = booking.side_of(actor)
        allowed_for = ALLOWED.get((booking.status, new_status))
        if side is None or allowed_for is None or allowed_for not in (side, BOTH):
            raise TransitionError("This change is not allowed.")
        price = validate_rules(booking, new_status, side, final_price, reason or "")
        old_status = booking.status
        _apply(booking, new_status, side, price, reason or "", timezone.now())
        booking.save()
        BookingEvent.objects.create(
            booking=booking, from_status=old_status, to_status=new_status, actor=actor, note=(reason or "")[:255]
        )
        _notify_other_party(booking, side)

        affects_score = new_status == S.COMPLETED or (new_status == S.CANCELLED and side == Side.WORKER)
        if affects_score:
            worker_id = booking.worker_id
            transaction.on_commit(lambda: _recalculate(worker_id))
    return booking


def _recalculate(worker_id):
    from apps.trust_engine.services import recalculate

    recalculate(worker_id, trigger="booking")
