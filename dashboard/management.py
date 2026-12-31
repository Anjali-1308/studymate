"""Totals for administrators, and publishing the content of a topic in one step.

Only totals leave this module. It never shows what one learner did, and it never reads notes.
"""

import datetime

from django.db import transaction
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import User
from goals.models import LearningGoal, LearningTopic
from learning_studio import exercises
from learning_studio.models import (
    ContentReport,
    ExerciseSubmission,
    Flashcard,
    GameRound,
    PracticeExercise,
    QuizAttempt,
    QuizQuestion,
    SharedContent,
    TopicContent,
)
from progress.models import StudyActivityLog
from syllabus.models import CatalogTopic, SyllabusRequest, SyllabusTemplate

Review = SharedContent.ReviewStatus

CONTENT = {
    "lessons": TopicContent,
    "questions": QuizQuestion,
    "cards": Flashcard,
    "exercises": PracticeExercise,
}
PERMISSIONS = [f"learning_studio.change_{model._meta.model_name}" for model in CONTENT.values()]
CHART_DAYS = 14


class ContentChanged(Exception):
    """Somebody changed the content after the page was opened."""


# --- Totals ---------------------------------------------------------------------------


def overview():
    now = timezone.now()
    week = now - datetime.timedelta(days=7)
    return {
        "users": _users(now),
        "goals": LearningGoal.objects.aggregate(
            total=Count("id"),
            active=Count("id", filter=Q(status=LearningGoal.Status.ACTIVE)),
            completed=Count("id", filter=Q(status=LearningGoal.Status.COMPLETED)),
        ),
        "topics": LearningTopic.objects.aggregate(
            total=Count("id"),
            completed=Count("id", filter=Q(status=LearningTopic.Status.COMPLETED)),
        ),
        "content": {name: _content_totals(model) for name, model in CONTENT.items()},
        "syllabi": SyllabusTemplate.objects.aggregate(
            total=Count("id"),
            published=Count("id", filter=Q(is_published=True)),
            needs_check=Count("id", filter=Q(needs_check=True)),
        ),
        "activity": {
            "quizzes": QuizAttempt.objects.filter(finished_at__gte=week).count(),
            "games": GameRound.objects.filter(finished_at__gte=week).count(),
            "practice": ExerciseSubmission.objects.filter(
                round=None, answered_at__gte=week
            ).count(),
        },
        "open_reports": ContentReport.objects.filter(status=ContentReport.Status.OPEN).count(),
        "searches": SyllabusRequest.objects.count(),
    }


def active_learners_by_day():
    """How many learners did something, for each of the last 14 days."""
    today = timezone.localdate()
    start = today - datetime.timedelta(days=CHART_DAYS - 1)
    rows = (
        StudyActivityLog.objects.filter(local_date__gte=start)
        .order_by()
        .values("local_date")
        .annotate(learners=Count("user", distinct=True))
    )
    found = {row["local_date"]: row["learners"] for row in rows}
    days = [start + datetime.timedelta(days=offset) for offset in range(CHART_DAYS)]
    return [{"date": day, "learners": found.get(day, 0)} for day in days]


def _users(now):
    """Learners only. Active means that something was done, not only that somebody logged in."""
    learners = User.objects.filter(is_staff=False)
    log = StudyActivityLog.objects.filter(user__is_staff=False).order_by()

    def active(days):
        since = now.date() - datetime.timedelta(days=days - 1)
        return log.filter(local_date__gte=since).values("user").distinct().count()

    return {
        "total": learners.count(),
        "verified": learners.filter(email_verified_at__isnull=False).count(),
        "new_this_week": learners.filter(date_joined__gte=now - datetime.timedelta(days=7)).count(),
        "active_7_days": active(7),
        "active_30_days": active(30),
    }


def _content_totals(model):
    return model.objects.aggregate(
        total=Count("id"),
        published=Count("id", filter=Q(is_published=True)),
        draft=Count("id", filter=Q(review_status=Review.DRAFT)),
    )


# --- Content by topic -----------------------------------------------------------------


def topics_with_content():
    """Every topic that has content, with the numbers of all and of published items."""
    totals = {}
    for name, model in CONTENT.items():
        rows = (
            model.objects.order_by()
            .values("topic")
            .annotate(total=Count("id"), published=Count("id", filter=Q(is_published=True)))
        )
        for row in rows:
            entry = totals.setdefault(row["topic"], {"total": 0, "published": 0})
            entry["total"] += row["total"]
            entry["published"] += row["published"]
            entry[name] = row["total"]
    topics = CatalogTopic.objects.filter(pk__in=totals).select_related("subject")
    return [
        {"topic": topic, **totals[topic.pk]}
        for topic in topics.order_by("subject__title", "subject_id", "id")
    ]


def topic_content(topic_id):
    """Everything about a topic for reading, with the right answers, in both languages."""
    topic = get_object_or_404(CatalogTopic.objects.select_related("subject"), pk=topic_id)
    items = PracticeExercise.objects.filter(topic=topic)
    return {
        "topic": topic,
        "lessons": TopicContent.objects.filter(topic=topic).prefetch_related("sections"),
        "questions": QuizQuestion.objects.filter(topic=topic).prefetch_related("options"),
        "cards": Flashcard.objects.filter(topic=topic),
        "exercises": [{"exercise": item, "solution": exercises.solution(item)} for item in items],
        "version": content_version(topic_id),
        "is_published": all(
            not model.objects.filter(topic=topic, is_published=False).exists()
            for model in CONTENT.values()
        ),
    }


def content_version(topic_id):
    """Changes with every edit, so nobody approves something they have not read."""
    parts = []
    for model in CONTENT.values():
        row = model.objects.filter(topic=topic_id).aggregate(
            number=Count("id"), latest=Max("updated_at")
        )
        latest = row["latest"].isoformat() if row["latest"] else "-"
        parts.append(f"{row['number']}/{latest}")
    return " ".join(parts)


@transaction.atomic
def publish_topic(topic_id, version):
    """Mark the content that was read as reviewed, and publish it."""
    get_object_or_404(CatalogTopic.objects.select_for_update(), pk=topic_id)
    if content_version(topic_id) != version:
        raise ContentChanged
    return sum(
        model.objects.filter(topic=topic_id).update(
            review_status=Review.REVIEWED, is_published=True
        )
        for model in CONTENT.values()
    )


def unpublish_topic(topic_id):
    get_object_or_404(CatalogTopic, pk=topic_id)
    return sum(
        model.objects.filter(topic=topic_id, is_published=True).update(is_published=False)
        for model in CONTENT.values()
    )
