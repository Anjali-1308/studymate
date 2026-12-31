"""Learners report mistakes in shared content, and administrators close the reports."""

import datetime

from django.db import transaction
from django.http import Http404
from django.utils import timezone

from accounts.models import User

from .exceptions import TooManyReports
from .models import ContentReport, Flashcard, PracticeExercise, QuizQuestion, TopicContent

MAX_PER_DAY = 20
MODELS = {
    ContentReport.Kind.LESSON: (TopicContent, "title"),
    ContentReport.Kind.QUESTION: (QuizQuestion, "text"),
    ContentReport.Kind.CARD: (Flashcard, "front"),
    ContentReport.Kind.EXERCISE: (PracticeExercise, "text"),
}


def reportable_content(kind, object_id):
    """Published content and its name, or a 404 response."""
    if kind not in MODELS:
        raise Http404
    model, name = MODELS[kind]
    content = model.objects.filter(pk=object_id, is_published=True).first()
    if content is None:
        raise Http404
    return content, getattr(content, name)


def content_of(report):
    """The reported content as it is now, or None when it was deleted."""
    model, _name = MODELS[report.kind]
    return model.objects.filter(pk=report.object_id).first()


@transaction.atomic
def report_content(user, kind, object_id, *, reason, message=""):
    """Save a report. A second one for the same content replaces the open one."""
    User.objects.select_for_update().get(pk=user.pk)
    _content, title = reportable_content(kind, object_id)
    fields = {"reason": reason, "message": message, "title": title[:200]}
    report = ContentReport.objects.filter(
        user=user, kind=kind, object_id=object_id, status=ContentReport.Status.OPEN
    ).first()
    if report:
        for name, value in fields.items():
            setattr(report, name, value)
        report.save(update_fields=list(fields))
        return report
    since = timezone.now() - datetime.timedelta(days=1)
    if ContentReport.objects.filter(user=user, created_at__gte=since).count() >= MAX_PER_DAY:
        raise TooManyReports
    return ContentReport.objects.create(user=user, kind=kind, object_id=object_id, **fields)


def close_reports(reports, status):
    """Close the open ones among the reports. Returns how many were closed."""
    return reports.filter(status=ContentReport.Status.OPEN).update(
        status=status, closed_at=timezone.now()
    )


def unpublish_reported(reports):
    """Take the reported content off the site. Returns how many items were hidden."""
    count = 0
    for kind, (model, _name) in MODELS.items():
        ids = [report.object_id for report in reports if report.kind == kind]
        count += model.objects.filter(pk__in=ids, is_published=True).update(is_published=False)
    return count
