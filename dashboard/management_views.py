from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.shortcuts import redirect, render
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.views.generic import View

from learning_studio.models import ContentReport

from . import management


class StaffView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """Visitors are sent to the login page, learners get a 403 response."""

    permission_required = ()

    def has_permission(self):
        return self.request.user.is_staff and super().has_permission()

    def handle_no_permission(self):
        self.raise_exception = self.request.user.is_authenticated
        return super().handle_no_permission()


class ManagementView(StaffView):
    def get(self, request):
        days = management.active_learners_by_day()
        chart = {
            "name": _("Active learners"),
            "labels": [date_format(day["date"], "j M") for day in days],
            "titles": [date_format(day["date"], "l, j F") for day in days],
            "values": [day["learners"] for day in days],
        }
        return render(
            request,
            "dashboard/management.html",
            {
                **management.overview(),
                "days": days,
                "chart_data": {"week": chart},
                "reports": ContentReport.objects.filter(status=ContentReport.Status.OPEN)[:5],
            },
        )


class ContentListView(StaffView):
    def get(self, request):
        topics = management.topics_with_content()
        return render(request, "dashboard/content_list.html", {"topics": topics})


class ContentTopicView(StaffView):
    """Read everything about a topic, then publish it in one step."""

    def get(self, request, topic_id):
        context = management.topic_content(topic_id)
        context["can_publish"] = request.user.has_perms(management.PERMISSIONS)
        return render(request, "dashboard/content_topic.html", context)


class ContentPublishView(StaffView):
    http_method_names = ["post", "options"]
    permission_required = management.PERMISSIONS

    def post(self, request, topic_id):
        if request.POST.get("action") == "unpublish":
            number = management.unpublish_topic(topic_id)
            messages.success(request, _("Unpublished: %(count)d") % {"count": number})
        elif request.POST.get("confirm") != "on":
            messages.error(request, _("Read everything first, and then tick the box."))
        else:
            try:
                number = management.publish_topic(topic_id, request.POST.get("version", ""))
            except management.ContentChanged:
                messages.error(
                    request, _("The content was changed in the meantime. Please read it again.")
                )
            else:
                messages.success(request, _("Published: %(count)d") % {"count": number})
        return redirect("dashboard:content_topic", topic_id)
