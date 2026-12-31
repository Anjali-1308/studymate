"""Collects the numbers of the progress page from all apps."""

import datetime

from django.db.models import Count, Q, Sum

from gamification.selectors import badges_for_user, streaks_for_user, study_minutes, total_points
from goals.models import LearningGoal, LearningTopic
from goals.selectors import goals_for_user
from learning_studio.models import QuizAttempt
from learning_studio.quiz import weak_topics
from planner.selectors import open_missed_sessions
from progress.models import StudyActivityLog
from progress.services import local_date

DAYS = 7
QUIZZES = 10


def totals(user):
    done = Q(status=LearningTopic.Status.COMPLETED)
    topics = LearningTopic.objects.filter(goal__user=user).aggregate(
        total=Count("id"), completed=Count("id", filter=done)
    )
    finished = Q(status=LearningGoal.Status.COMPLETED)
    goals = LearningGoal.objects.filter(user=user).aggregate(
        total=Count("id"), completed=Count("id", filter=finished)
    )
    return {
        "goals": goals["total"],
        "goals_completed": goals["completed"],
        "topics": topics["total"],
        "topics_completed": topics["completed"],
        "topics_pending": topics["total"] - topics["completed"],
        "missed_sessions": open_missed_sessions(user).count(),
        "study_minutes": study_minutes(user),
        "points": total_points(user),
    }


def weekly_activity(user):
    """Minutes and activities of the last seven days, also for days without any."""
    today = local_date(user)
    start = today - datetime.timedelta(days=DAYS - 1)
    rows = (
        StudyActivityLog.objects.filter(user=user, local_date__range=(start, today))
        .order_by()
        .values("local_date")
        .annotate(total=Sum("minutes"), number=Count("id"))
    )
    found = {row["local_date"]: row for row in rows}
    days = []
    for offset in range(DAYS):
        day = start + datetime.timedelta(days=offset)
        row = found.get(day, {"total": 0, "number": 0})
        days.append({"date": day, "minutes": row["total"], "activities": row["number"]})
    return days


def latest_quizzes(user):
    """The last finished quizzes, the oldest first."""
    attempts = (
        QuizAttempt.objects.filter(user=user, finished_at__isnull=False)
        .select_related("topic")
        .order_by("-finished_at", "-id")[:QUIZZES]
    )
    return list(reversed(attempts))


def overview(user):
    return {
        "totals": totals(user),
        "streaks": streaks_for_user(user),
        "week": weekly_activity(user),
        "quizzes": latest_quizzes(user),
        "weak_attempts": weak_topics(user),
        "goals": goals_for_user(user),
        "badges": badges_for_user(user),
    }
