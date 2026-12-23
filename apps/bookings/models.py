from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse


class BookingStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    ACCEPTED = "accepted", "Accepted"
    REJECTED = "rejected", "Rejected"
    IN_PROGRESS = "in_progress", "In Progress"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class Side(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    WORKER = "worker", "Service provider"


# Statuses after which the worker may see the customer's address and phone.
CONTACT_VISIBLE_STATUSES = {BookingStatus.ACCEPTED, BookingStatus.IN_PROGRESS, BookingStatus.COMPLETED}
OPEN_STATUSES = {BookingStatus.PENDING, BookingStatus.ACCEPTED, BookingStatus.IN_PROGRESS}


class Booking(models.Model):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings")
    worker = models.ForeignKey("workers.WorkerProfile", on_delete=models.PROTECT, related_name="bookings")
    category = models.ForeignKey("services.ServiceCategory", on_delete=models.PROTECT, related_name="bookings")
    area = models.ForeignKey("services.ServiceArea", on_delete=models.PROTECT, related_name="bookings")
    address = models.CharField(max_length=255, help_text="Shared with the provider only after the booking is accepted.")
    description = models.TextField(help_text="Describe the problem or the work needed.")
    scheduled_at = models.DateTimeField()
    quoted_price = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    final_price = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    status = models.CharField(max_length=12, choices=BookingStatus.choices, default=BookingStatus.PENDING, db_index=True)
    cancelled_by = models.CharField(max_length=10, choices=Side.choices, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    is_demo = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True, help_text="When the booking was rejected or cancelled.")

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["worker", "status"], name="idx_booking_worker_status"),
            models.Index(fields=["customer", "status"], name="idx_booking_customer_status"),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(quoted_price__gte=0), name="ck_booking_quoted_nonneg"),
            models.CheckConstraint(
                condition=models.Q(final_price__isnull=True) | models.Q(final_price__gte=0), name="ck_booking_final_nonneg"
            ),
        ]

    def __str__(self):
        return f"#{self.pk} {self.category} by {self.worker} for {self.customer}"

    def get_absolute_url(self):
        return reverse("bookings:detail", args=[self.pk])

    @property
    def reference(self):
        return f"SS-{self.pk:05d}" if self.pk else "SS-new"

    def side_of(self, user):
        """Which side of this booking the user is on: 'customer', 'worker' or None."""
        if user is None or not user.is_authenticated:
            return None
        if self.customer_id == user.id:
            return Side.CUSTOMER
        if self.worker.user_id == user.id:
            return Side.WORKER
        return None

    @property
    def contact_visible(self):
        return self.status in CONTACT_VISIBLE_STATUSES

    @property
    def is_open(self):
        return self.status in OPEN_STATUSES

    @property
    def was_accepted(self):
        return self.accepted_at is not None

    @property
    def cancelled_by_worker_after_accept(self):
        return self.status == BookingStatus.CANCELLED and self.cancelled_by == Side.WORKER and self.accepted_at is not None


class BookingEvent(models.Model):
    """Audit log: one row for the creation and every status change of a booking."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="events")
    from_status = models.CharField(max_length=12, choices=BookingStatus.choices, blank=True)
    to_status = models.CharField(max_length=12, choices=BookingStatus.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="booking_events")
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.booking.reference}: {self.from_status or 'new'} → {self.to_status}"
