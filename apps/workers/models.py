from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.deconstruct import deconstructible

MAX_PHOTO_BYTES = 2 * 1024 * 1024
MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


@deconstructible
class PrivateStorage(FileSystemStorage):
    """Storage outside MEDIA_ROOT: files have no public URL and are streamed only to administrators."""

    def __init__(self):
        super().__init__(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)

    def __eq__(self, other):
        return isinstance(other, PrivateStorage)

    def url(self, name):
        # Private files have no public URL; they are streamed by workers:document to administrators only.
        raise ValueError("Private verification documents have no public URL.")


def validate_photo_size(f):
    if f.size > MAX_PHOTO_BYTES:
        raise ValidationError("The photo must be 2 MB or smaller.")


def validate_document_size(f):
    if f.size > MAX_DOCUMENT_BYTES:
        raise ValidationError("The document must be 5 MB or smaller.")


class VerificationStatus(models.TextChoices):
    UNVERIFIED = "unverified", "Not verified"
    PENDING = "pending", "Verification pending"
    VERIFIED = "verified", "Verified"
    REJECTED = "rejected", "Verification rejected"


class Confidence(models.TextChoices):
    NONE = "none", "Not enough data"
    LOW = "low", "Low"
    MEDIUM = "medium", "Medium"
    HIGH = "high", "High"


class WorkerProfileQuerySet(models.QuerySet):
    def listed(self):
        """Profiles complete enough to appear in search: headline, at least one service and one area."""
        return (
            self.filter(user__is_active=True)
            .exclude(headline="")
            .filter(services__isnull=False, service_areas__isnull=False)
            .distinct()
        )


class WorkerProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="worker_profile")
    headline = models.CharField(max_length=120, blank=True, help_text="e.g. Plumber – bathroom fittings and leak repair")
    bio = models.TextField(blank=True, help_text="Professional description shown on your public profile.")
    experience_years = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(60)])
    photo = models.ImageField(
        upload_to="photos/%Y/%m/", null=True, blank=True,
        validators=[validate_photo_size, FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    id_document = models.FileField(
        upload_to="verification/%Y/%m/", storage=PrivateStorage(), null=True, blank=True,
        validators=[validate_document_size, FileExtensionValidator(["pdf", "jpg", "jpeg", "png"])],
        help_text="Private. Visible only to administrators.",
    )
    base_price = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("0"), validators=[MinValueValidator(0)],
        help_text="Indicative starting price in INR.",
    )
    is_available = models.BooleanField(default=True, help_text="Accepting new booking requests.")
    working_days = models.CharField(max_length=20, default="0,1,2,3,4,5", help_text="Weekday numbers, Monday = 0.")
    verification_status = models.CharField(
        max_length=12, choices=VerificationStatus.choices, default=VerificationStatus.UNVERIFIED, db_index=True
    )
    verification_note = models.CharField(max_length=255, blank=True)
    verification_requested_at = models.DateTimeField(null=True, blank=True)

    # Cached values, refreshed only by the trust engine (controlled redundancy for fast search).
    trust_score = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    trust_confidence = models.CharField(max_length=6, choices=Confidence.choices, default=Confidence.NONE)
    completed_jobs = models.PositiveIntegerField(default=0)
    avg_rating = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal("0"))
    review_count = models.PositiveIntegerField(default=0)

    is_demo = models.BooleanField(default=False, help_text="Fictional demonstration record created by seed_demo.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    categories = models.ManyToManyField("services.ServiceCategory", through="WorkerService", related_name="workers")
    areas = models.ManyToManyField("services.ServiceArea", through="WorkerServiceArea", related_name="workers")

    objects = WorkerProfileQuerySet.as_manager()

    class Meta:
        ordering = ["-trust_score", "id"]
        indexes = [models.Index(fields=["trust_score"], name="idx_worker_trust")]
        constraints = [
            models.CheckConstraint(condition=models.Q(base_price__gte=0), name="ck_worker_base_price_nonneg"),
            models.CheckConstraint(
                condition=models.Q(trust_score__isnull=True) | models.Q(trust_score__gte=0, trust_score__lte=100),
                name="ck_worker_trust_range",
            ),
        ]

    def __str__(self):
        return self.display_name

    def get_absolute_url(self):
        return reverse("workers:profile", args=[self.pk])

    @property
    def display_name(self):
        return self.user.get_full_name() or self.user.email

    @property
    def is_verified(self):
        return self.verification_status == VerificationStatus.VERIFIED

    # --- availability --------------------------------------------------------
    @property
    def working_day_numbers(self):
        return [int(d) for d in self.working_days.split(",") if d.strip().isdigit()]

    @property
    def working_day_names(self):
        return [WEEKDAYS[d] for d in self.working_day_numbers if 0 <= d < 7]

    def works_on(self, date):
        return date.weekday() in self.working_day_numbers

    # --- profile state -----------------------------------------------------
    def completion_items(self):
        """Seven profile items used for the completion meter on the worker dashboard."""
        has_services = self.services.exists()
        has_areas = self.service_areas.exists()
        return [
            ("Profile photo", bool(self.photo)),
            ("Headline", bool(self.headline.strip())),
            ("Professional description (30+ characters)", len(self.bio.strip()) >= 30),
            ("Work experience", self.experience_years > 0),
            ("At least one service with a price", has_services),
            ("At least one service area", has_areas),
            ("Verification document submitted", bool(self.id_document) or self.verification_status != VerificationStatus.UNVERIFIED),
        ]

    def profile_completion(self):
        items = self.completion_items()
        return round(100 * sum(1 for _, done in items if done) / len(items))

    @property
    def is_listed(self):
        return bool(self.headline.strip()) and self.services.exists() and self.service_areas.exists() and self.user.is_active

    @property
    def is_new_provider(self):
        return self.completed_jobs < 3

    def price_for(self, category):
        """Indicative price for a category, falling back to the base price."""
        if category is not None:
            for ws in self.services.all():
                if ws.category_id == category.id:
                    return ws.price
        return self.base_price


class PriceUnit(models.TextChoices):
    VISIT = "visit", "per visit"
    HOUR = "hour", "per hour"
    JOB = "job", "per job"


class WorkerService(models.Model):
    """Junction: a worker offers a category at an indicative price."""

    worker = models.ForeignKey(WorkerProfile, on_delete=models.CASCADE, related_name="services")
    category = models.ForeignKey("services.ServiceCategory", on_delete=models.PROTECT, related_name="worker_services")
    price = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    price_unit = models.CharField(max_length=6, choices=PriceUnit.choices, default=PriceUnit.VISIT)

    class Meta:
        ordering = ["category__name"]
        constraints = [
            models.UniqueConstraint(fields=["worker", "category"], name="uq_worker_category"),
            models.CheckConstraint(condition=models.Q(price__gte=0), name="ck_workerservice_price_nonneg"),
        ]

    def __str__(self):
        return f"{self.worker} – {self.category} (₹{self.price} {self.get_price_unit_display()})"


class WorkerServiceArea(models.Model):
    """Junction: a worker serves a locality."""

    worker = models.ForeignKey(WorkerProfile, on_delete=models.CASCADE, related_name="service_areas")
    area = models.ForeignKey("services.ServiceArea", on_delete=models.PROTECT, related_name="worker_links")

    class Meta:
        ordering = ["area__name"]
        constraints = [models.UniqueConstraint(fields=["worker", "area"], name="uq_worker_area")]

    def __str__(self):
        return f"{self.worker} – {self.area}"
