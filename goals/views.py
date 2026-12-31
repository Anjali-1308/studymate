import datetime
import math

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.generic import View

from accounts.profile_services import get_profile
from syllabus.selectors import category_counts, published_template, search_templates
from syllabus.services import record_missing_syllabus

from . import selectors, services
from .exceptions import GoalError
from .forms import GoalForm
from .models import LearningGoal, LearningTopic


class GoalListView(LoginRequiredMixin, View):
    def get(self, request):
        status = request.GET.get("status")
        if status not in LearningGoal.Status.values:
            status = ""
        return render(
            request,
            "goals/list.html",
            {
                "goals": selectors.goals_for_user(request.user, status),
                "daily_load": selectors.daily_load(request.user),
                "selected_status": status,
                "statuses": [("", _("All")), *LearningGoal.Status.choices],
            },
        )


class GoalStartView(LoginRequiredMixin, View):
    """ "What do you want to learn?" With ?goal= it adds topics to an existing goal."""

    def get(self, request):
        query = request.GET.get("q", "").strip()[:200]
        goal = None
        if request.GET.get("goal", "").isdecimal():
            goal = selectors.goal_for_user(request.user, int(request.GET["goal"]))
        category = request.GET.get("category", "")
        # Hundreds of cards help nobody: first a search or a category, then the list.
        templates = search_templates(query, category) if query or category else []
        if query and not category and not templates:
            record_missing_syllabus(query)
        return render(
            request,
            "goals/start.html",
            {
                "query": query,
                "category": category,
                "categories": category_counts(),
                "templates": templates,
                "goal": goal,
            },
        )


class GoalCreateView(LoginRequiredMixin, View):
    """?template= fills in the form and, after saving, adds the topics of that syllabus."""

    def dispatch(self, request, *args, **kwargs):
        self.template = published_template(request.GET.get("template"))
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        today = timezone.localdate()
        initial = {
            "start_date": today,
            "title": request.GET.get("title", "")[:200],
            "level": get_profile(request.user).level,
        }
        if self.template:
            daily = LearningGoal._meta.get_field("daily_minutes").default
            days = math.ceil(self.template.total_minutes / daily)
            initial |= {
                "title": self.template.local_title,
                "subject": self.template.subject.local_title,
                "level": self.template.level,
                "planning_mode": LearningGoal.PlanningMode.SUGGESTED,
                "target_date": today + datetime.timedelta(days=days),
            }
        return self.show(request, GoalForm(initial=initial))

    def post(self, request):
        form = GoalForm(request.POST)
        if form.is_valid():
            try:
                goal = services.create_goal(request.user, form.cleaned_data, template=self.template)
            except GoalError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Your goal is saved."))
                return redirect("goals:detail", goal.pk)
        return self.show(request, form)

    def show(self, request, form):
        return render(request, "goals/form.html", {"form": form, "template": self.template})


class GoalDetailView(LoginRequiredMixin, View):
    def get(self, request, pk):
        goal = selectors.goal_for_user(request.user, pk)
        topics = list(selectors.topics_for_goal(request.user, pk))
        done = LearningTopic.Status.COMPLETED
        return render(
            request,
            "goals/detail.html",
            {
                "goal": goal,
                "topics": topics,
                "next_topic": next((topic for topic in topics if topic.status != done), None),
                "daily_load": selectors.daily_load(request.user),
            },
        )


class GoalEditView(LoginRequiredMixin, View):
    def get(self, request, pk):
        goal = selectors.goal_for_user(request.user, pk)
        return self.show(request, GoalForm(instance=goal), pk)

    def post(self, request, pk):
        form = GoalForm(request.POST, instance=selectors.goal_for_user(request.user, pk))
        if form.is_valid():
            try:
                services.update_goal(request.user, pk, form.cleaned_data)
            except GoalError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Your goal is saved."))
                return redirect("goals:detail", pk)
        return self.show(request, form, pk)

    def show(self, request, form, pk):
        return render(request, "goals/form.html", {"form": form, "goal_id": pk})


class GoalStatusView(LoginRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk):
        try:
            services.change_status(request.user, pk, request.POST.get("action"))
        except GoalError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, _("The goal's status is changed."))
        return redirect("goals:detail", pk)


class GoalDeleteView(LoginRequiredMixin, View):
    def get(self, request, pk):
        goal = selectors.goal_for_user(request.user, pk)
        return render(request, "goals/confirm_delete.html", {"goal": goal})

    def post(self, request, pk):
        services.delete_goal(request.user, pk)
        messages.success(request, _("Your goal is deleted."))
        return redirect("goals:list")
