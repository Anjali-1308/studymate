import datetime

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext as _
from django.views.generic import View

from goals.selectors import topic_for_user

from . import selectors, services
from .exceptions import PlannerError
from .forms import NewSessionForm, SessionForm, StudiedForm

ONE_WEEK = datetime.timedelta(days=7)


def week_url(date):
    return f"{reverse('planner:timetable')}?week={date.isoformat()}"


def posted_time(request):
    """The suggested time from the form, or None when it was tampered with."""
    try:
        return parse_datetime(request.POST.get("start", ""))
    except ValueError:
        return None


def show_warnings(request, warnings):
    for warning in warnings:
        messages.warning(request, str(warning))


class TimetableView(LoginRequiredMixin, View):
    def get(self, request):
        services.mark_missed(request.user)
        today = selectors.local_today(request.user)
        try:
            chosen = datetime.date.fromisoformat(request.GET.get("week", ""))
        except ValueError:
            chosen = today
        if abs(chosen - today) > datetime.timedelta(days=3650):
            chosen = today
        monday = chosen - datetime.timedelta(days=chosen.weekday())
        goal_forecasts = selectors.forecasts(request.user)
        return render(
            request,
            "planner/timetable.html",
            {
                "days": selectors.week_plan(request.user, monday),
                "previous_url": week_url(monday - ONE_WEEK),
                "next_url": week_url(monday + ONE_WEEK),
                "forecasts": goal_forecasts,
                "needs_update": selectors.needs_update(request.user, goal_forecasts),
                "suggestions": services.suggestions(request.user),
                "now": timezone.now(),
            },
        )


class GenerateView(LoginRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request):
        try:
            count = services.generate_timetable(request.user)
        except PlannerError as error:
            messages.error(request, str(error))
        else:
            messages.success(
                request, _("Your timetable is ready. Sessions: %(count)d") % {"count": count}
            )
        return redirect("planner:timetable")


class SessionAddView(LoginRequiredMixin, View):
    def get(self, request):
        initial = {"date": selectors.local_today(request.user)}
        return self.show(request, NewSessionForm(user=request.user, initial=initial))

    def post(self, request):
        form = NewSessionForm(request.POST, user=request.user)
        if form.is_valid():
            try:
                _session, warnings = services.add_session(request.user, **form.cleaned_data)
            except PlannerError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Your session is saved."))
                show_warnings(request, warnings)
                return redirect(week_url(form.cleaned_data["date"]))
        return self.show(request, form)

    def show(self, request, form):
        return render(request, "planner/session_form.html", {"form": form})


class SessionEditView(LoginRequiredMixin, View):
    def get(self, request, pk):
        session = selectors.session_for_user(request.user, pk)
        start = timezone.localtime(session.starts_at)
        initial = {"date": start.date(), "start_time": start.time(), "minutes": session.minutes}
        if session.is_missed:
            initial["date"] = selectors.local_today(request.user)
        return self.show(request, SessionForm(initial=initial), session)

    def post(self, request, pk):
        session = selectors.session_for_user(request.user, pk)
        form = SessionForm(request.POST)
        # A missed session stays as a record, so it gets a new one instead of moving.
        change = services.reschedule if session.is_missed else services.move_session
        if form.is_valid():
            try:
                _session, warnings = change(request.user, pk, **form.cleaned_data)
            except PlannerError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Your session is saved."))
                show_warnings(request, warnings)
                return redirect(week_url(form.cleaned_data["date"]))
        return self.show(request, form, session)

    def show(self, request, form, session):
        return render(request, "planner/session_form.html", {"form": form, "session": session})


class SessionActionView(LoginRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk):
        session = selectors.session_for_user(request.user, pk)
        action = request.POST.get("action")
        try:
            if action in ("done", "undo"):
                services.set_done(request.user, pk, action == "done")
            elif action == "delete":
                services.delete_session(request.user, pk)
                messages.success(request, _("The session is deleted."))
            elif action == "reject":
                services.reject_suggestion(request.user, pk)
                messages.success(request, _("The missed session is removed from the list."))
            elif action == "accept":
                services.accept_suggestion(request.user, pk, posted_time(request))
                messages.success(request, _("The session has a new time."))
        except PlannerError as error:
            messages.error(request, str(error))
        if request.POST.get("from") == "dashboard":
            return redirect("dashboard:home")
        if action in ("accept", "reject"):
            return redirect("planner:timetable")
        return redirect(week_url(timezone.localtime(session.starts_at).date()))


class AcceptAllView(LoginRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request):
        count = services.accept_all_suggestions(request.user)
        messages.success(request, _("Sessions with a new time: %(count)d") % {"count": count})
        return redirect("planner:timetable")


class StudyView(LoginRequiredMixin, View):
    """The timer. The learner decides how long to study; 15 minutes is only a suggestion."""

    def get(self, request, pk):
        session = selectors.session_for_user(request.user, pk)
        elapsed = 0
        if session.started_at and not session.is_completed:
            elapsed = max(0, int((timezone.now() - session.started_at).total_seconds()))
        form = StudiedForm(initial={"minutes": min(720, max(1, elapsed // 60))})
        return self.show(request, session, form, elapsed)

    def post(self, request, pk):
        action = request.POST.get("action")
        if action == "start":
            try:
                services.start_study(request.user, pk)
            except PlannerError as error:
                messages.error(request, str(error))
            return redirect("planner:study", pk)

        session = selectors.session_for_user(request.user, pk)
        form = StudiedForm(request.POST)
        if not form.is_valid():
            return self.show(request, session, form, 0)
        services.set_done(request.user, pk, True, studied_minutes=form.cleaned_data["minutes"])
        messages.success(request, _("Well done! Your study time is saved."))
        return redirect("planner:study", pk)

    def show(self, request, session, form, elapsed):
        return render(
            request,
            "planner/study.html",
            {"session": session, "form": form, "elapsed": elapsed},
        )


class StudyNowView(LoginRequiredMixin, View):
    """Study or repeat any topic at once, as often as the learner likes."""

    http_method_names = ["post", "options"]

    def post(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        session = services.study_now(request.user, topic)
        return redirect("planner:study", session.pk)
