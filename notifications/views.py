from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.generic import View

from . import services
from .forms import PreferencesForm
from .texts import render as render_text

PER_PAGE = 20


class NotificationListView(LoginRequiredMixin, View):
    def get(self, request):
        found = services.notifications_for_user(request.user)
        page = Paginator(found, PER_PAGE).get_page(request.GET.get("page"))
        items = []
        for notification in page:
            title, text = render_text(notification)
            items.append({"notification": notification, "title": title, "text": text})
        return render(request, "notifications/list.html", {"page": page, "items": items})

    def post(self, request):
        services.mark_read(request.user)
        return redirect("notifications:list")


class NotificationOpenView(LoginRequiredMixin, View):
    """Marks a notification as read and goes to its page."""

    http_method_names = ["post", "options"]

    def post(self, request, pk):
        notification = get_object_or_404(services.notifications_for_user(request.user), pk=pk)
        services.mark_read(request.user, pk)
        return redirect(notification.path)


class PreferencesView(LoginRequiredMixin, View):
    def get(self, request):
        return self.show(request, self.form(request))

    def post(self, request):
        form = self.form(request, request.POST)
        if form.is_valid():
            services.set_preferences(request.user, form.choices())
            messages.success(request, _("Your settings are saved."))
            return redirect("notifications:preferences")
        return self.show(request, form)

    def form(self, request, data=None):
        return PreferencesForm(data, preferences=services.preferences_for_user(request.user))

    def show(self, request, form):
        return render(request, "notifications/preferences.html", {"form": form})


class EmailOffView(View):
    """The link in every reminder. It works without a login, but only after a click."""

    def get(self, request, token):
        self.user(token)
        return render(request, "notifications/email_off.html", {"is_done": False})

    def post(self, request, token):
        services.turn_email_off(self.user(token))
        return render(request, "notifications/email_off.html", {"is_done": True})

    def user(self, token):
        user = services.user_from_token(token)
        if user is None:
            raise Http404
        return user
