"""Decides what a learner should be told now.

Every rule returns the kind, a name for the event, the values for the text and the page to open.
The name keeps an event from being announced twice, so the rules may run as often as you like.
"""

import datetime
from dataclasses import dataclass, field

from django.db.models import Exists, OuterRef, Q
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.profile_services import get_availability, get_profile
from goals.models import LearningGoal
from goals.selectors import active_goals
from learning_studio.models import FlashcardProgress, UserNote
from learning_studio.notes import notes_to_revise
from learning_studio.quiz import weak_topics
from planner.models import StudySession
from planner.selectors import open_missed_sessions, sessions_between, user_zone
from progress.models import StudyActivityLog

from .models import Kind

# A reminder that comes hours too late is only a nuisance.
WINDOW = datetime.timedelta(hours=2)
MORNING = datetime.time(9, 0)
EVENING = datetime.time(21, 0)
BEFORE_A_SESSION = datetime.timedelta(minutes=15)
# Sessions with only a short break between them are announced once.
SAME_BLOCK = datetime.timedelta(minutes=30)
DAYS_BEFORE_DEADLINE = (0, 1, 3, 7)

Status = StudySession.Status


@dataclass
class Event:
    kind: str
    key: str
    path: str
    data: dict = field(default_factory=dict)


def is_time_for(time, now):
    """Whether now, in the learner's timezone, is at most two hours after the given time."""
    start = datetime.datetime.combine(now.date(), time, tzinfo=now.tzinfo)
    return start <= now < start + WINDOW


def users_with_reminders():
    """Everyone for whom a rule can find something. The others cost no further queries."""
    goals = LearningGoal.objects.filter(user=OuterRef("pk"), status=LearningGoal.Status.ACTIVE)
    notes = UserNote.objects.filter(user=OuterRef("pk"), revise_on__isnull=False)
    return User.objects.filter(Exists(goals) | Exists(notes))


def events_for_user(user):
    """Everything that should be announced now."""
    now = timezone.now().astimezone(user_zone(user))
    return [event for rule in RULES for event in rule(user, now)]


def daily(user, now):
    """At the time from the profile, on study days, unless something was done already."""
    time = get_profile(user).reminder_time
    if time is None or not is_time_for(time, now):
        return
    today = now.date()
    weekdays = {slot.weekday for slot in get_availability(user) if slot.is_active}
    if today.weekday() not in weekdays or not active_goals(user).exists():
        return
    if StudyActivityLog.objects.filter(user=user, local_date=today).exists():
        return
    sessions = sessions_between(user, today, today).filter(status=Status.PLANNED).count()
    yield Event(Kind.DAILY, f"{today}", reverse("dashboard:home"), {"sessions": sessions})


def upcoming(user, now):
    """Shortly before the first session of a block."""
    sessions = StudySession.objects.filter(user=user, goal__status=LearningGoal.Status.ACTIVE)
    soon = sessions.filter(
        status=Status.PLANNED,
        started_at=None,
        starts_at__gt=now,
        starts_at__lte=now + BEFORE_A_SESSION,
    )
    session = soon.select_related("topic").order_by("starts_at").first()
    if session is None:
        return
    is_in_a_block = sessions.filter(
        ~Q(status=Status.MISSED),
        starts_at__lt=session.starts_at,
        ends_at__gt=session.starts_at - SAME_BLOCK,
    ).exists()
    if not is_in_a_block:
        start = session.starts_at.astimezone(now.tzinfo)
        yield Event(
            Kind.UPCOMING,
            f"{session.pk}:{start.isoformat()}",
            reverse("planner:timetable"),
            {"topic": session.topic.title, "time": f"{start:%H:%M}"},
        )


def missed(user, now):
    """In the evening, about the sessions missed since the evening before."""
    if not is_time_for(EVENING, now):
        return
    since = now - datetime.timedelta(days=1)
    number = open_missed_sessions(user).filter(ends_at__gt=since).count()
    if number:
        data = {"sessions": number}
        yield Event(Kind.MISSED, f"{now.date()}", reverse("planner:timetable"), data)


def revision(user, now):
    """Flashcards and notes that are due."""
    if not is_time_for(_morning(user), now):
        return
    cards = FlashcardProgress.objects.filter(
        user=user, due_date__lte=now.date(), topic__goal__status=LearningGoal.Status.ACTIVE
    ).select_related("topic")
    notes = notes_to_revise(user).count()
    first = cards.order_by("due_date", "id").first()
    if first:
        path = reverse("learning_studio:flashcards", args=[first.topic.goal_id, first.topic_id])
    elif notes:
        path = reverse("learning_studio:notes")
    else:
        return
    yield Event(Kind.REVISION, f"{now.date()}", path, {"cards": cards.count(), "notes": notes})


def deadline(user, now):
    if not is_time_for(_morning(user), now):
        return
    dates = [now.date() + datetime.timedelta(days=days) for days in DAYS_BEFORE_DEADLINE]
    for goal in active_goals(user).filter(target_date__in=dates):
        yield Event(
            Kind.DEADLINE,
            f"{goal.pk}:{goal.target_date}:{(goal.target_date - now.date()).days}",
            reverse("goals:detail", args=[goal.pk]),
            {"goal": goal.title, "date": goal.target_date.isoformat()},
        )


def quiz(user, now):
    """At most one suggestion a week, two days after a difficult quiz at the earliest."""
    if not is_time_for(_morning(user), now):
        return
    before = now - datetime.timedelta(days=2)
    attempt = next((item for item in weak_topics(user) if item.finished_at < before), None)
    if attempt:
        year, week, _weekday = now.isocalendar()
        topic = attempt.topic
        yield Event(
            Kind.QUIZ,
            f"{year}-{week}",
            reverse("learning_studio:quiz", args=[topic.goal_id, topic.pk]),
            {"topic": topic.title},
        )


def _morning(user):
    return get_profile(user).reminder_time or MORNING


RULES = (daily, upcoming, missed, revision, deadline, quiz)
