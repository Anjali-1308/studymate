from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.forms import BootstrapFormMixin

from .models import LearningGoal
from .services import EDITABLE_FIELDS, check_dates


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        # Browsers accept only this format, whatever the page language is.
        super().__init__(format="%Y-%m-%d", **kwargs)


class GoalForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = LearningGoal
        fields = EDITABLE_FIELDS
        labels = {
            "title": _("Goal"),
            "description": _("Details (optional)"),
            "subject": _("Subject"),
            "level": _("Level"),
            "start_date": _("Start date"),
            "target_date": _("Target date"),
            "daily_minutes": _("Study time per day (minutes)"),
            "planning_mode": _("Topics"),
        }
        help_texts = {
            "title": _("For example: Learn Python in 60 days"),
            "subject": _("For example: Python, Java or English"),
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "start_date": DateInput(),
            "target_date": DateInput(),
        }

    def clean(self):
        data = super().clean()
        if data.get("start_date") and data.get("target_date"):
            check_dates(data["start_date"], data["target_date"], is_new=self.instance.pk is None)
        return data
