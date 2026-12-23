from io import BytesIO

from django import forms
from django.core.files.uploadedfile import InMemoryUploadedFile
from PIL import Image, ImageOps

from apps.services.models import ServiceArea, ServiceCategory

from .models import WEEKDAYS, WorkerProfile, WorkerService, WorkerServiceArea, validate_photo_size

PHOTO_MAX_SIDE = 600


def resize_photo(uploaded):
    """Shrink a validated photo to at most 600x600 and re-encode it (strips metadata)."""
    img = Image.open(uploaded)
    img = ImageOps.exif_transpose(img)
    img.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
    fmt = "PNG" if img.mode in ("RGBA", "LA", "P") else "JPEG"
    if fmt == "JPEG" and img.mode != "RGB":
        img = img.convert("RGB")
    buf = BytesIO()
    img.save(buf, format=fmt, quality=85, optimize=True)
    ext = "png" if fmt == "PNG" else "jpg"
    name = uploaded.name.rsplit(".", 1)[0][:60] + "." + ext
    return InMemoryUploadedFile(buf, "photo", name, f"image/{ext.replace('jpg', 'jpeg')}", buf.tell(), None)


class WorkerProfileForm(forms.ModelForm):
    working_days = forms.TypedMultipleChoiceField(
        choices=[(i, d) for i, d in enumerate(WEEKDAYS)], coerce=int,
        widget=forms.CheckboxSelectMultiple, label="Working days", required=False,
    )
    service_areas = forms.ModelMultipleChoiceField(
        queryset=ServiceArea.objects.filter(is_active=True), widget=forms.CheckboxSelectMultiple,
        label="Localities you serve", required=False,
    )

    class Meta:
        model = WorkerProfile
        fields = ("headline", "bio", "experience_years", "base_price", "photo", "is_available")
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 5}),
            "photo": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }
        labels = {"experience_years": "Years of experience", "base_price": "Starting price (₹)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["working_days"].initial = self.instance.working_day_numbers
            self.fields["service_areas"].initial = [a.area_id for a in self.instance.service_areas.all()]
        self.fields["headline"].required = True

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "content_type"):  # a new upload, already validated as an image
            validate_photo_size(photo)  # check the original upload, before it is shrunk
            photo.seek(0)
            return resize_photo(photo)
        return photo

    def save(self, commit=True):
        profile = super().save(commit=False)
        profile.working_days = ",".join(str(d) for d in sorted(self.cleaned_data.get("working_days") or []))
        if commit:
            profile.save()
            wanted = set(self.cleaned_data.get("service_areas") or [])
            current = {link.area: link for link in profile.service_areas.select_related("area")}
            for area, link in current.items():
                if area not in wanted:
                    link.delete()
            for area in wanted - set(current):
                WorkerServiceArea.objects.create(worker=profile, area=area)
        return profile


class WorkerServiceForm(forms.ModelForm):
    class Meta:
        model = WorkerService
        fields = ("category", "price", "price_unit")
        labels = {"price": "Indicative price (₹)", "price_unit": "Unit"}

    def __init__(self, *args, worker=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.worker = worker
        qs = ServiceCategory.objects.filter(is_active=True)
        if worker is not None:
            qs = qs.exclude(worker_services__worker=worker)
        self.fields["category"].queryset = qs

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.worker = self.worker
        if commit:
            obj.save()
        return obj


class VerificationForm(forms.ModelForm):
    class Meta:
        model = WorkerProfile
        fields = ("id_document",)
        labels = {"id_document": "Identity or trade document (PDF, JPG or PNG, max 5 MB)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["id_document"].required = True


SORT_CHOICES = [
    ("relevance", "Best match"),
    ("trust", "Trust Score"),
    ("rating", "Rating"),
    ("price", "Price: low to high"),
    ("experience", "Experience"),
]


class SearchForm(forms.Form):
    q = forms.CharField(required=False, max_length=80, label="Keyword",
                        widget=forms.TextInput(attrs={"placeholder": "e.g. leak, fan, AC gas"}))
    category = forms.ModelChoiceField(queryset=ServiceCategory.objects.filter(is_active=True), required=False,
                                      to_field_name="slug", empty_label="All services")
    area = forms.ModelChoiceField(queryset=ServiceArea.objects.filter(is_active=True), required=False,
                                  empty_label="All of Greater Noida", label="Locality")
    verified = forms.BooleanField(required=False, label="Verified only")
    available = forms.BooleanField(required=False, label="Available now")
    max_price = forms.DecimalField(required=False, min_value=0, max_digits=8, decimal_places=0, label="Max price (₹)")
    sort = forms.ChoiceField(choices=SORT_CHOICES, required=False, initial="relevance")
