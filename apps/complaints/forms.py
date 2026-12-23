from django import forms

from .models import Complaint, ComplaintStatus


class ComplaintForm(forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ("complaint_type", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}
        help_texts = {"description": "At least 20 characters. Describe what happened factually."}


class ResolveForm(forms.Form):
    status = forms.ChoiceField(choices=[
        (ComplaintStatus.UNDER_REVIEW, "Under review"),
        (ComplaintStatus.UPHELD, "Upheld – counts in the Trust Score"),
        (ComplaintStatus.DISMISSED, "Dismissed – no effect on the Trust Score"),
    ])
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}), label="Administrator notes")
