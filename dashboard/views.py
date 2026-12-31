from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.utils.formats import date_format
from django.utils.timezone import localtime
from django.utils.translation import gettext as _
from django.views.generic import TemplateView

from gamification.selectors import streaks_for_user, total_points
from gamification.services import check_achievements
from goals import selectors
from learning_studio.notes import notes_to_revise
from learning_studio.quiz import weak_topics
from planner.selectors import local_today, open_missed_sessions, sessions_between
from planner.services import mark_missed
from tutor import ai

from .progress import overview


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
            streaks=streaks_for_user(user),
            points=total_points(user),
            note_count=notes_to_revise(user).count(),
            weak_attempts=weak_topics(user),
            ask_text=self.request.GET.get("q", "")[:150],
            ai_is_connected=ai.is_connected(),
            missed_count=open_missed_sessions(user).count(),
            **kwargs,
        )


class ProgressView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard/progress.html"

    def get_context_data(self, **kwargs):
        user = self.request.user
        mark_missed(user)
        # A new badge, a changed profile or a new day can complete a badge without an activity.
        check_achievements(user)
        data = overview(user)
        hours, minutes = divmod(data["totals"]["study_minutes"], 60)
        return super().get_context_data(
            **data, hours=hours, minutes=minutes, chart_data=chart_data(data), **kwargs
        )


def chart_data(data):
    """Labels in the learner's language, and plain numbers."""
    week, quizzes = data["week"], data["quizzes"]
    return {
        "week": {
            "name": _("Minutes"),
            "labels": [date_format(day["date"], "D") for day in week],
            "titles": [date_format(day["date"], "l, j F") for day in week],
            "values": [day["minutes"] for day in week],
        },
        "quizzes": {
            "name": _("Percent"),
            "labels": [str(number) for number in range(1, len(quizzes) + 1)],
            "titles": [
                f"{attempt.topic.title}, {date_format(localtime(attempt.finished_at), 'j F')}"
                for attempt in quizzes
            ],
            "values": [attempt.percent for attempt in quizzes],
        },
    }
