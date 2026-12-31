from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.forms import BootstrapFormMixin

from .models import LearningGoal, LearningTopic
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


class TopicForm(BootstrapFormMixin, forms.ModelForm):
    prerequisites = forms.ModelMultipleChoiceField(
        label=_("Study these first (optional)"),
        queryset=LearningTopic.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = LearningTopic
        fields = ("title", "description", "estimated_minutes", "priority")
        labels = {
            "title": _("Topic"),
            "description": _("Details (optional)"),
            "estimated_minutes": _("Time needed (minutes)"),
            "priority": _("Priority"),
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, goal, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["prerequisites"]
        # Only this goal's topics are valid choices, whatever the browser sends.
        field.queryset = goal.topics.exclude(pk=self.instance.pk)
        field.widget.attrs["class"] = "form-check-input me-1"
        if self.instance.pk:
            links = self.instance.prerequisite_links.all()
            self.initial["prerequisites"] = [link.requires_id for link in links]
        if not field.queryset.exists():
            del self.fields["prerequisites"]


class BulkTopicForm(BootstrapFormMixin, forms.Form):
    titles = forms.CharField(
        label=_("Topics, one on each line"),
        max_length=20000,
        widget=forms.Textarea(attrs={"rows": 10}),
    )
    estimated_minutes = forms.IntegerField(
        label=_("Time for each topic (minutes)"), min_value=5, max_value=6000, initial=60
    )
