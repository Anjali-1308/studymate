import datetime

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.generic import View

from . import selectors, services
from .exceptions import PlannerError
from .forms import NewSessionForm, SessionForm

ONE_WEEK = datetime.timedelta(days=7)


def week_url(date):
    return f"{reverse('planner:timetable')}?week={date.isoformat()}"


def show_warnings(request, warnings):
    for warning in warnings:
        messages.warning(request, str(warning))


class TimetableView(LoginRequiredMixin, View):
    def get(self, request):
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
        return self.show(request, SessionForm(initial=initial), session)

    def post(self, request, pk):
        session = selectors.session_for_user(request.user, pk)
        form = SessionForm(request.POST)
        if form.is_valid():
            try:
                _session, warnings = services.move_session(request.user, pk, **form.cleaned_data)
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
        except PlannerError as error:
            messages.error(request, str(error))
        if request.POST.get("from") == "dashboard":
            return redirect("dashboard:home")
        return redirect(week_url(timezone.localtime(session.starts_at).date()))
