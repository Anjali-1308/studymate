from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.forms import BootstrapFormMixin

from .models import ContentReport, UserNote
from .notes import topics_of


class TopicChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, topic):
        return f"{topic.goal.title}: {topic.title}"


class NoteForm(BootstrapFormMixin, forms.ModelForm):
    topic = TopicChoiceField(
        label=_("Topic (optional)"), queryset=UserNote.objects.none(), required=False
    )

    class Meta:
        model = UserNote
        fields = ("title", "body", "topic")
        labels = {"title": _("Title"), "body": _("Note")}
        help_texts = {
            "body": _("Use **bold**, `code`, and lines that start with - for a list."),
        }
        widgets = {"body": forms.Textarea(attrs={"rows": 12})}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        # Topics of other users are not a valid choice.
        self.fields["topic"].queryset = topics_of(user)


class ReportForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = ContentReport
        fields = ("reason", "message")
        labels = {
            "reason": _("What is the problem?"),
            "message": _("Details (optional)"),
        }
        widgets = {"message": forms.Textarea(attrs={"rows": 4})}
