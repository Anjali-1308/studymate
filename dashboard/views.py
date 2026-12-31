from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.views.generic import TemplateView

from goals import selectors
from learning_studio.notes import notes_to_revise
from learning_studio.quiz import weak_topics
from planner.selectors import local_today, open_missed_sessions, sessions_between
from planner.services import mark_missed


class LandingView(TemplateView):
    template_name = "dashboard/landing.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard:home")
        return super().dispatch(request, *args, **kwargs)


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard/home.html"

    def get_context_data(self, **kwargs):
        user = self.request.user
        mark_missed(user)
        today = local_today(user)
        return super().get_context_data(
            goals=selectors.active_goals(user),
            daily_load=selectors.daily_load(user),
            sessions=sessions_between(user, today, today),
            note_count=notes_to_revise(user).count(),
            weak_attempts=weak_topics(user),
            missed_count=open_missed_sessions(user).count(),
            **kwargs,
        )
