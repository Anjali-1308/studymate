from django import forms

from .models import Kind


class PreferencesForm(forms.Form):
    """Two checkboxes for every kind."""

    def __init__(self, *args, preferences, **kwargs):
        super().__init__(*args, **kwargs)
        self.kinds = [item.kind for item in preferences]
        for item in preferences:
            for name in ("in_app", "email"):
                self.fields[f"{item.kind}-{name}"] = forms.BooleanField(
                    required=False,
                    initial=getattr(item, name),
                    widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
                )

    def rows(self):
        return [
            {
                "label": Kind(kind).label,
                "in_app": self[f"{kind}-in_app"],
                "email": self[f"{kind}-email"],
            }
            for kind in self.kinds
        ]

    def choices(self):
        data = self.cleaned_data
        return {kind: (data[f"{kind}-in_app"], data[f"{kind}-email"]) for kind in self.kinds}
