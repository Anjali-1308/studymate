from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.generic import View

from accounts.profile_services import get_profile

from . import selectors, services
from .exceptions import GoalError
from .forms import GoalForm
from .models import LearningGoal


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


class GoalCreateView(LoginRequiredMixin, View):
    def get(self, request):
        initial = {
            "start_date": timezone.localdate(),
            "level": get_profile(request.user).level,
        }
        return self.show(request, GoalForm(initial=initial))

    def post(self, request):
        form = GoalForm(request.POST)
        if form.is_valid():
            try:
                goal = services.create_goal(request.user, form.cleaned_data)
            except GoalError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Your goal is saved."))
                return redirect("goals:detail", goal.pk)
        return self.show(request, form)

    def show(self, request, form):
        return render(request, "goals/form.html", {"form": form})


class GoalDetailView(LoginRequiredMixin, View):
    def get(self, request, pk):
        return render(
            request,
            "goals/detail.html",
            {
                "goal": selectors.goal_for_user(request.user, pk),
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
