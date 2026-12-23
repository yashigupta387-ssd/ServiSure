from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from apps.services.models import ServiceArea

from .models import Role, User

ROLE_CHOICES = [
    (Role.CUSTOMER, "I need services (Customer)"),
    (Role.WORKER, "I provide services (Service provider)"),
]


class RegistrationForm(UserCreationForm):
    role = forms.ChoiceField(choices=ROLE_CHOICES, widget=forms.RadioSelect, initial=Role.CUSTOMER, label="I want to")
    locality = forms.ModelChoiceField(
        queryset=ServiceArea.objects.filter(is_active=True), required=False,
        empty_label="Choose a locality", label="Locality (optional)",
    )

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "locality")
        widgets = {
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "10-digit mobile", "autocomplete": "tel"}),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email is already registered. Please log in instead.")
        return email

    def validate_unique(self):
        # The friendly message in clean_email already covers the unique email.
        exclude = self._get_validation_exclusions()
        exclude.add("email")
        try:
            self.instance.validate_unique(exclude=exclude)
        except forms.ValidationError as e:
            self._update_errors(e)


class EmailLoginForm(AuthenticationForm):
    username = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}))

    error_messages = {
        "invalid_login": "The email or password is incorrect.",
        "inactive": "This account has been deactivated.",
    }

    def clean(self):
        if self.cleaned_data.get("username"):
            self.cleaned_data["username"] = self.cleaned_data["username"].lower()
        return super().clean()


class ProfileForm(forms.ModelForm):
    locality = forms.ModelChoiceField(queryset=ServiceArea.objects.filter(is_active=True), required=False,
                                      empty_label="Select your locality")

    class Meta:
        model = User
        fields = ("first_name", "last_name", "phone", "locality")
