from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.generic import View

from syllabus.selectors import published_template

from . import selectors, topic_services
from .exceptions import GoalError
from .forms import BulkTopicForm, TopicForm
from .models import LearningTopic


class TopicFormView(LoginRequiredMixin, View):
    """Shared by the add and edit pages."""

    def get_topic(self):
        return None

    def save(self, data):
        raise NotImplementedError

    def get(self, request, **kwargs):
        return self.show(self.build_form())

    def post(self, request, **kwargs):
        form = self.build_form(request.POST)
        if form.is_valid():
            try:
                self.save(form.cleaned_data)
            except GoalError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Your topic is saved."))
                return redirect("goals:detail", self.kwargs["pk"])
        return self.show(form)

    def build_form(self, data=None):
        self.goal = selectors.goal_for_user(self.request.user, self.kwargs["pk"])
        return TopicForm(data, goal=self.goal, instance=self.get_topic())

    def show(self, form):
        return render(self.request, "goals/topic_form.html", {"form": form, "goal": self.goal})


class TopicAddView(TopicFormView):
    def save(self, data):
        topic_services.add_topic(self.request.user, self.kwargs["pk"], data)


class TopicEditView(TopicFormView):
    def get_topic(self):
        return selectors.topic_for_user(
            self.request.user, self.kwargs["pk"], self.kwargs["topic_id"]
        )

    def save(self, data):
        topic_services.update_topic(
            self.request.user, self.kwargs["pk"], self.kwargs["topic_id"], data
        )


class TopicBulkAddView(LoginRequiredMixin, View):
    def get(self, request, pk):
        return self.show(request, pk, BulkTopicForm())

    def post(self, request, pk):
        form = BulkTopicForm(request.POST)
        if form.is_valid():
            try:
                count = topic_services.add_many(
                    request.user,
                    pk,
                    form.cleaned_data["titles"].splitlines(),
                    estimated_minutes=form.cleaned_data["estimated_minutes"],
                )
            except GoalError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Topics added: %(count)d") % {"count": count})
                return redirect("goals:detail", pk)
        return self.show(request, pk, form)

    def show(self, request, pk, form):
        goal = selectors.goal_for_user(request.user, pk)
        return render(request, "goals/topic_bulk_form.html", {"form": form, "goal": goal})


class TopicActionView(LoginRequiredMixin, View):
    """The small buttons in the topic list."""

    http_method_names = ["post", "options"]

    def post(self, request, pk, topic_id):
        action = request.POST.get("action")
        if action in LearningTopic.Status.values:
            topic_services.set_status(request.user, pk, topic_id, action)
        elif action in ("up", "down"):
            topic_services.move_topic(request.user, pk, topic_id, action)
        elif action == "delete":
            topic_services.delete_topic(request.user, pk, topic_id)
            messages.success(request, _("Your topic is deleted."))
        else:
            selectors.topic_for_user(request.user, pk, topic_id)
        return redirect("goals:detail", pk)


class ApplyTemplateView(LoginRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk):
        selectors.goal_for_user(request.user, pk)
        template = published_template(request.POST.get("template"))
        if template is None:
            messages.error(request, _("This syllabus is not available."))
        else:
            try:
                count = topic_services.apply_template(request.user, pk, template)
            except GoalError as error:
                messages.error(request, str(error))
            else:
                messages.success(request, _("Topics added: %(count)d") % {"count": count})
        return redirect("goals:detail", pk)
