from django import forms

YES_NO = [(True, "Yes"), (False, "No")]


def _to_bool(value):
    return value in (True, "True", "true", "1", 1)


class ReviewForm(forms.Form):
    rating = forms.TypedChoiceField(choices=[(i, f"{i} star{'s' if i > 1 else ''}") for i in range(5, 0, -1)],
                                    coerce=int, widget=forms.RadioSelect, label="Your rating")
    comment = forms.CharField(min_length=10, max_length=1000, widget=forms.Textarea(attrs={"rows": 4}),
                              label="Your feedback", help_text="10–1000 characters. Describe the work and the service.")
    arrived_on_time = forms.TypedChoiceField(choices=YES_NO, coerce=_to_bool, widget=forms.RadioSelect,
                                             label="Did the provider arrive on time?")
    price_as_agreed = forms.TypedChoiceField(choices=YES_NO, coerce=_to_bool, widget=forms.RadioSelect,
                                             label="Was the final price as agreed?")
