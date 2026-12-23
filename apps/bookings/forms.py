from datetime import timedelta

from django import forms
from django.utils import timezone

from apps.services.models import ServiceArea, ServiceCategory

from .models import Booking


class BookingForm(forms.ModelForm):
    """Booking request for one worker: only the worker's own categories and areas can be chosen."""

    scheduled_at = forms.DateTimeField(
        label="Preferred date and time",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"],
    )

    class Meta:
        model = Booking
        fields = ("category", "area", "scheduled_at", "address", "description")
        labels = {"category": "Service", "area": "Locality", "address": "Full address"}
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3, "placeholder": "e.g. Kitchen tap leaking since yesterday"}),
            "address": forms.TextInput(attrs={"placeholder": "Flat / house no., tower, society", "autocomplete": "street-address"}),
        }

    def __init__(self, *args, worker, **kwargs):
        super().__init__(*args, **kwargs)
        self.worker = worker
        self.fields["category"].queryset = ServiceCategory.objects.filter(worker_services__worker=worker, is_active=True)
        self.fields["category"].empty_label = "Choose a service"
        self.fields["area"].queryset = ServiceArea.objects.filter(worker_links__worker=worker, is_active=True)
        self.fields["area"].empty_label = "Choose a locality"
        if not self.is_bound:
            # Pre-select a category passed by slug (e.g. from the search page).
            slug = self.initial.get("category")
            if slug and not str(slug).isdigit():
                cat = self.fields["category"].queryset.filter(slug=slug).first()
                self.initial["category"] = cat.pk if cat else None
            if len(self.fields["category"].queryset) == 1:
                self.initial["category"] = self.fields["category"].queryset[0].pk
        tomorrow = (timezone.localtime() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        self.fields["scheduled_at"].initial = tomorrow
        self.fields["scheduled_at"].widget.attrs["min"] = timezone.localtime().strftime("%Y-%m-%dT%H:%M")

    def clean_scheduled_at(self):
        when = self.cleaned_data["scheduled_at"]
        now = timezone.now()
        if when <= now:
            raise forms.ValidationError("Choose a date and time in the future.")
        if when > now + timedelta(days=60):
            raise forms.ValidationError("Bookings can be made up to 60 days in advance.")
        return when

    def clean_description(self):
        text = self.cleaned_data["description"].strip()
        if len(text) < 10:
            raise forms.ValidationError("Please describe the work in at least 10 characters.")
        return text

    def clean(self):
        cleaned = super().clean()
        if not self.worker.is_available:
            raise forms.ValidationError("This provider is not accepting new requests at the moment.")
        from .services import slot_problems
        for problem in slot_problems(self.worker, cleaned.get("area"), cleaned.get("scheduled_at")):
            self.add_error("scheduled_at" if "locality" not in problem else "area", problem)
        return cleaned


class StatusChangeForm(forms.Form):
    new_status = forms.CharField(max_length=12)
    final_price = forms.DecimalField(required=False, min_value=0, max_digits=8, decimal_places=2)
    reason = forms.CharField(required=False, max_length=255)
