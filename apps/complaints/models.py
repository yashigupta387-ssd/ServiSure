from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator
from django.db import models


class ComplaintType(models.TextChoices):
    LATE_ARRIVAL = "late_arrival", "Late arrival"
    NO_SHOW = "no_show", "Did not turn up"
    POOR_QUALITY = "poor_quality", "Poor quality of work"
    OVERCHARGING = "overcharging", "Charged more than agreed"
    BEHAVIOUR = "behaviour", "Unprofessional behaviour"
    DAMAGE = "damage", "Damage to property"
    OTHER = "other", "Other"


class ComplaintStatus(models.TextChoices):
    OPEN = "open", "Open"
    UNDER_REVIEW = "under_review", "Under review"
    UPHELD = "upheld", "Upheld"
    DISMISSED = "dismissed", "Dismissed"


RESOLVED_STATUSES = {ComplaintStatus.UPHELD, ComplaintStatus.DISMISSED}


class Complaint(models.Model):
    """
    A booking-linked complaint. A complaint is only an allegation: it affects the
    worker's Trust Score only after an administrator marks it Upheld.
    """

    booking = models.ForeignKey("bookings.Booking", on_delete=models.CASCADE, related_name="complaints")
    raised_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="complaints_raised")
    complaint_type = models.CharField("type", max_length=14, choices=ComplaintType.choices)
    description = models.TextField(validators=[MinLengthValidator(20)])
    status = models.CharField(max_length=12, choices=ComplaintStatus.choices, default=ComplaintStatus.OPEN, db_index=True)
    admin_notes = models.TextField(blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints_resolved"
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def clean(self):
        super().clean()
        booking = getattr(self, "booking", None) if self.booking_id else None
        if booking is not None and booking.accepted_at is None:
            raise ValidationError("A complaint can be raised only for a booking the provider had accepted.")

    def __str__(self):
        return f"Complaint #{self.pk} on {self.booking.reference} ({self.get_status_display()})"

    @property
    def worker(self):
        return self.booking.worker

    @property
    def is_resolved(self):
        return self.status in RESOLVED_STATUSES
