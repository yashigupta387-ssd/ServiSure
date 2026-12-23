from django.db import transaction
from django.utils import timezone

from apps.accounts.notifications import notify

from .models import Complaint, ComplaintStatus, RESOLVED_STATUSES

ADMIN_TRANSITIONS = {
    ComplaintStatus.OPEN: {ComplaintStatus.UNDER_REVIEW, ComplaintStatus.UPHELD, ComplaintStatus.DISMISSED},
    ComplaintStatus.UNDER_REVIEW: {ComplaintStatus.UPHELD, ComplaintStatus.DISMISSED},
    ComplaintStatus.UPHELD: {ComplaintStatus.UNDER_REVIEW},      # re-open on appeal
    ComplaintStatus.DISMISSED: {ComplaintStatus.UNDER_REVIEW},
}


class ComplaintError(Exception):
    pass


def update_status(complaint_id, new_status, admin, notes=""):
    """Administrator moves a complaint through its workflow; resolutions trigger a Trust Score update."""
    with transaction.atomic():
        complaint = Complaint.objects.select_for_update().select_related("booking__worker__user", "raised_by").get(
            pk=complaint_id
        )
        if new_status not in ADMIN_TRANSITIONS.get(complaint.status, set()):
            raise ComplaintError(
                f"A complaint that is {complaint.get_status_display()} cannot be moved to "
                f"{ComplaintStatus(new_status).label}."
            )
        was_upheld = complaint.status == ComplaintStatus.UPHELD
        complaint.status = new_status
        if notes.strip():
            complaint.admin_notes = notes.strip()
        if new_status in RESOLVED_STATUSES:
            complaint.resolved_by = admin
            complaint.resolved_at = timezone.now()
        else:
            complaint.resolved_by = None
            complaint.resolved_at = None
        complaint.save()

        ref = complaint.booking.reference
        link = f"/complaints/{complaint.pk}/"
        label = complaint.get_status_display().lower()
        notify(complaint.raised_by, f"Your complaint about booking {ref} is now {label}.", link)
        if new_status in RESOLVED_STATUSES:
            outcome = ("was upheld and counts in your Trust Score" if new_status == ComplaintStatus.UPHELD
                       else "was dismissed and does not affect your Trust Score")
            notify(complaint.booking.worker.user, f"A complaint about booking {ref} {outcome}.", "/worker/")

        if new_status == ComplaintStatus.UPHELD or was_upheld:
            worker_id = complaint.booking.worker_id

            def _recalc():
                from apps.trust_engine.services import recalculate

                recalculate(worker_id, trigger="complaint")

            transaction.on_commit(_recalc)
    return complaint
