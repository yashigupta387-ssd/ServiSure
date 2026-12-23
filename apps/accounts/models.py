from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models

phone_validator = RegexValidator(
    r"^[6-9]\d{9}$", "Enter a valid 10-digit Indian mobile number (without +91)."
)


class Role(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    WORKER = "worker", "Service provider"
    ADMIN = "admin", "Administrator"


class UserManager(BaseUserManager):
    """Manager for a user model that logs in with email instead of username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        if not extra.get("is_staff") or not extra.get("is_superuser"):
            raise ValueError("Superuser must have is_staff=True and is_superuser=True.")
        user = self._create_user(email, password, **extra)
        UserRole.objects.get_or_create(user=user, role=Role.ADMIN)
        return user


class User(AbstractUser):
    """One account per person. What the person may do is decided by UserRole rows."""

    username = None
    email = models.EmailField("email address", unique=True)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=15, blank=True, validators=[phone_validator])
    locality = models.ForeignKey(
        "services.ServiceArea", null=True, blank=True, on_delete=models.SET_NULL, related_name="residents",
        help_text="Default locality used for recommendations.",
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name"]

    objects = UserManager()

    class Meta:
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return self.get_full_name() or self.email

    # --- roles -------------------------------------------------------------
    @property
    def role_set(self):
        if not hasattr(self, "_role_cache"):
            self._role_cache = set(self.roles.values_list("role", flat=True)) if self.pk else set()
        return self._role_cache

    def has_role(self, role):
        if role == Role.ADMIN:
            # Administrator access is the staff flag alone, the same check admin_required makes.
            return self.is_staff
        return role in self.role_set

    def has_any_role(self, *roles):
        return any(self.has_role(r) for r in roles)

    def add_role(self, role):
        UserRole.objects.get_or_create(user=self, role=role)
        if hasattr(self, "_role_cache"):
            del self._role_cache

    @property
    def is_customer(self):
        return self.has_role(Role.CUSTOMER)

    @property
    def is_worker(self):
        return self.has_role(Role.WORKER)

    @property
    def is_platform_admin(self):
        return self.is_staff

    @property
    def initials(self):
        parts = [self.first_name[:1], self.last_name[:1]]
        return "".join(p for p in parts if p).upper() or self.email[:1].upper()


class UserRole(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="roles")
    role = models.CharField(max_length=10, choices=Role.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role"], name="uq_user_role")]
        ordering = ["user_id", "role"]

    def __str__(self):
        return f"{self.user} – {self.get_role_display()}"


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=255)
    link = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read"], name="idx_notif_user_read")]

    def __str__(self):
        return f"To {self.user}: {self.message[:40]}"
