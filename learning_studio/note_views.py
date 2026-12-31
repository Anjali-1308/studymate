"""Pages for private notes and for reporting mistakes."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.generic import View

from . import notes, reports
from .exceptions import StudioError
from .forms import NoteForm, ReportForm
from .models import ContentReport
from .practice_views import whole_number

NOTES_PER_PAGE = 20


class NoteListView(LoginRequiredMixin, View):
    def get(self, request):
        search = request.GET.get("q", "").strip()[:100]
        found = notes.notes_for_user(request.user, search=search)
        return render(
            request,
            "learning_studio/notes.html",
            {
                "page": Paginator(found, NOTES_PER_PAGE).get_page(request.GET.get("page")),
                "search": search,
                "to_revise": [] if search else notes.notes_to_revise(request.user)[:10],
            },
        )


class NoteView(LoginRequiredMixin, View):
    def get(self, request, pk):
        note = notes.note_for_user(request.user, pk)
        return render(
            request,
            "learning_studio/note.html",
            {"note": note, "pauses": notes.REVISION_PAUSES},
        )


class NoteFormView(LoginRequiredMixin, View):
    """Adds a note, or changes one."""

    def get(self, request, pk=None):
        note = notes.note_for_user(request.user, pk) if pk else None
        initial = {} if note else {"topic": whole_number(request.GET.get("topic"))}
        return self.show(request, NoteForm(user=request.user, instance=note, initial=initial))

    def post(self, request, pk=None):
        note = notes.note_for_user(request.user, pk) if pk else None
        form = NoteForm(request.POST, user=request.user, instance=note)
        if form.is_valid():
            try:
                if pk:
                    notes.update_note(request.user, pk, **form.cleaned_data)
                else:
                    pk = notes.create_note(request.user, **form.cleaned_data).pk
            except StudioError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Your note is saved."))
                return redirect("learning_studio:note", pk)
        return self.show(request, form)

    def show(self, request, form):
        return render(request, "learning_studio/note_form.html", {"form": form})


class NoteDeleteView(LoginRequiredMixin, View):
    """Asks first, because a deleted note cannot be brought back."""

    def get(self, request, pk):
        note = notes.note_for_user(request.user, pk)
        return render(request, "learning_studio/note_delete.html", {"note": note})

    def post(self, request, pk):
        notes.delete_note(request.user, pk)
        messages.success(request, _("Your note is deleted."))
        return redirect("learning_studio:notes")


class NoteRevisionView(LoginRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk):
        days = whole_number(request.POST.get("days"))
        notes.note_for_user(request.user, pk)
        if days in (0, *notes.REVISION_PAUSES):
            notes.plan_revision(request.user, pk, days)
        return redirect("learning_studio:note", pk)


class ReportView(LoginRequiredMixin, View):
    def get(self, request, kind, object_id):
        return self.show(request, kind, object_id, ReportForm())

    def post(self, request, kind, object_id):
        form = ReportForm(request.POST)
        if form.is_valid():
            try:
                reports.report_content(request.user, kind, object_id, **form.cleaned_data)
            except StudioError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Thank you. We will look at it."))
                return redirect(self.back_to(request))
        return self.show(request, kind, object_id, form)

    def show(self, request, kind, object_id, form):
        _content, title = reports.reportable_content(kind, object_id)
        return render(
            request,
            "learning_studio/report.html",
            {
                "form": form,
                "content_title": title,
                "kind_label": ContentReport.Kind(kind).label,
                "next": self.back_to(request),
            },
        )

    def back_to(self, request):
        """The page the learner came from, but never another site."""
        url = request.POST.get("next") or request.GET.get("next") or ""
        is_ours = url_has_allowed_host_and_scheme(
            url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        )
        return url if is_ours else reverse("dashboard:home")
