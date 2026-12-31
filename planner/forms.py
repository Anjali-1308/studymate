from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.forms import BootstrapFormMixin
from goals.forms import DateInput
from goals.models import LearningGoal, LearningTopic


class SessionForm(BootstrapFormMixin, forms.Form):
    date = forms.DateField(label=_("Date"), widget=DateInput())
    start_time = forms.TimeField(
        label=_("Start time"), widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"})
    )
    minutes = forms.IntegerField(
        label=_("Length (minutes)"), min_value=5, max_value=240, initial=15
    )


class TopicChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, topic):
        return f"{topic.goal.title}: {topic.title}"


class NewSessionForm(SessionForm):
    topic = TopicChoiceField(label=_("Topic"), queryset=LearningTopic.objects.none())
    field_order = ["topic", "date", "start_time", "minutes"]

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["topic"].queryset = (
            LearningTopic.objects.filter(goal__user=user, goal__status=LearningGoal.Status.ACTIVE)
            .select_related("goal")
            .order_by("goal", "sequence", "id")
        )


class StudiedForm(BootstrapFormMixin, forms.Form):
    minutes = forms.IntegerField(
        label=_("Minutes you studied"),
        min_value=1,
        max_value=720,
        help_text=_("Change it if needed."),
    )
