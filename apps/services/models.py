from django.db import models
from django.urls import reverse


class ServiceCategory(models.Model):
    """A kind of service, e.g. Plumbing or Electrical."""

    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)
    icon = models.CharField(max_length=40, default="tools", help_text="Bootstrap Icons name, e.g. 'droplet'.")
    description = models.CharField(max_length=200, blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "service categories"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("workers:search") + f"?category={self.slug}"


class ServiceArea(models.Model):
    """A locality of Greater Noida. Localities are grouped into zones for nearby matching."""

    name = models.CharField(max_length=80, unique=True)
    zone = models.CharField(max_length=60, db_index=True)
    city = models.CharField(max_length=60, default="Greater Noida")
    pincode = models.CharField(max_length=6, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["zone", "name"]

    def __str__(self):
        return self.name
