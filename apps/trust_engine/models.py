from django.db import models


class Trigger(models.TextChoices):
    BOOKING = "booking", "Booking completed or cancelled"
    REVIEW = "review", "Review submitted or moderated"
    COMPLAINT = "complaint", "Complaint resolved"
    SEED = "seed", "Demonstration data"
    MANUAL = "manual", "Manual recalculation"


class TrustScoreHistory(models.Model):
    """One row per recalculation. score NULL means Not Enough Data Yet."""

    worker = models.ForeignKey("workers.WorkerProfile", on_delete=models.CASCADE, related_name="trust_history")
    score = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    completion = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    punctuality = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    feedback = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    complaint = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    cancellation = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    pricing = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    jobs_considered = models.PositiveIntegerField(default=0)
    confidence = models.CharField(max_length=6, default="none")
    evidence = models.JSONField(default=dict, blank=True, help_text="Counts behind the components, for explanations.")
    trigger = models.CharField(max_length=10, choices=Trigger.choices, default=Trigger.MANUAL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "trust score history"
        indexes = [models.Index(fields=["worker", "created_at"], name="idx_trust_worker_created")]

    def __str__(self):
        value = self.score if self.score is not None else "Not Enough Data Yet"
        return f"{self.worker} – {value} ({self.get_trigger_display()})"
