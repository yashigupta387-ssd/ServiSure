from django.conf import settings
from django.core.validators import MaxLengthValidator, MaxValueValidator, MinLengthValidator, MinValueValidator
from django.db import models


class Review(models.Model):
    """One verified review per completed booking (enforced by the unique booking FK)."""

    booking = models.OneToOneField("bookings.Booking", on_delete=models.CASCADE, related_name="review")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_written")
    worker = models.ForeignKey("workers.WorkerProfile", on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(validators=[MinLengthValidator(10), MaxLengthValidator(1000)])
    arrived_on_time = models.BooleanField(help_text="Did the provider arrive at the agreed time?")
    price_as_agreed = models.BooleanField(help_text="Did the final price match what was agreed?")
    is_visible = models.BooleanField(default=True, help_text="Administrators can hide a review after moderation.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="ck_review_rating_range"),
        ]
        indexes = [models.Index(fields=["worker", "is_visible"], name="idx_review_worker_visible")]

    def __str__(self):
        return f"{self.rating}★ for {self.worker} ({self.booking.reference})"
