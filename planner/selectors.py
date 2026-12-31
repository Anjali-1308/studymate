"""Reads. Every function takes the user, and another user's session looks like a missing one."""

import datetime
import math
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.profile_services import get_availability, get_profile
from goals.models import LearningGoal, LearningTopic
from goals.selectors import active_goals

from . import scheduler
from .models import StudySession

Status = StudySession.Status
Kind = StudySession.Kind


def user_zone(user):
    return ZoneInfo(get_profile(user).timezone)


def local_today(user):
    return timezone.localdate(timezone=user_zone(user))


def day_start(user, date):
    return datetime.datetime.combine(date, datetime.time(), tzinfo=user_zone(user))


def session_for_user(user, session_id):
    """The user's own session, or a 404 response."""
    sessions = StudySession.objects.filter(user=user).select_related("goal", "topic", "reschedule")
    return get_object_or_404(sessions, pk=session_id)


def sessions_between(user, first, last):
    """Sessions on the dates first to last, both included, in the user's timezone."""
    return StudySession.objects.filter(
        user=user,
        starts_at__gte=day_start(user, first),
        starts_at__lt=day_start(user, last + datetime.timedelta(days=1)),
    ).select_related("goal", "topic", "reschedule")


@dataclass
class DayPlan:
    date: datetime.date
    sessions: list
    limit: int
    is_today: bool

    @property
    def minutes(self):
        return sum(session.counted_minutes for session in self.sessions)

    @property
    def is_over_limit(self):
        return self.minutes > self.limit


def week_plan(user, first):
    """Seven days from the given date."""
    zone, today, limit = user_zone(user), local_today(user), get_profile(user).daily_minutes
    dates = [first + datetime.timedelta(days=offset) for offset in range(7)]
    by_date = {date: [] for date in dates}
    for session in sessions_between(user, dates[0], dates[-1]):
        by_date[session.starts_at.astimezone(zone).date()].append(session)
    return [DayPlan(date, by_date[date], limit, date == today) for date in dates]


def open_missed_sessions(user):
    """Missed sessions that still make sense and that the learner has not decided about."""
    return (
        StudySession.objects.filter(
            user=user,
            status=Status.MISSED,
            reschedule=None,
            goal__status=LearningGoal.Status.ACTIVE,
        )
        .exclude(kind=Kind.STUDY, topic__status=LearningTopic.Status.COMPLETED)
        .select_related("goal", "topic")
    )


@dataclass
class Forecast:
    goal: LearningGoal
    remaining: int  # minutes of study still to do
    planned: int  # minutes of that work in the timetable
    finish_date: datetime.date | None
    needed_per_day: int | None
    missed: int = 0  # minutes that wait for a new time
    has_surplus: bool = False  # more is planned than still needed

    @property
    def state(self):
        if not self.goal.topic_count:
            return "no_topics"
        if not self.remaining:
            return "done"
        if not self.planned:
            return "not_planned"
        if self.finish_date > self.goal.target_date:
            return "late"
        if self.planned < self.remaining:
            return "incomplete"
        return "on_time"


def minutes_by_topic(user, **filters):
    """Study minutes for each topic, without revision."""
    totals = {}
    sessions = StudySession.objects.filter(user=user, kind=Kind.STUDY, **filters)
    for session in sessions.only("topic_id", "minutes", "studied_minutes", "status"):
        totals[session.topic_id] = totals.get(session.topic_id, 0) + session.counted_minutes
    return totals


def forecasts(user):
    """For each active goal: when it will be finished, and whether that is in time."""
    today, zone = local_today(user), user_zone(user)
    weekdays = {slot.weekday for slot in get_availability(user) if slot.is_active}
    done = minutes_by_topic(user, status=Status.COMPLETED)
    upcoming = {"status": Status.PLANNED, "ends_at__gt": timezone.now()}
    planned = minutes_by_topic(user, **upcoming)
    chosen = minutes_by_topic(user, is_locked=True, **upcoming)
    missed = {}
    for session in open_missed_sessions(user).filter(kind=Kind.STUDY):
        missed[session.topic_id] = missed.get(session.topic_id, 0) + session.minutes
    last = {}
    for topic_id, starts_at in StudySession.objects.filter(
        user=user, kind=Kind.STUDY, **upcoming
    ).values_list("topic_id", "starts_at"):
        last[topic_id] = max(starts_at, last.get(topic_id, starts_at))

    result = []
    for goal in active_goals(user).prefetch_related("topics"):
        topics = [t for t in goal.topics.all() if t.status != LearningTopic.Status.COMPLETED]
        remaining = sum(max(0, t.estimated_minutes - done.get(t.pk, 0)) for t in topics)
        ends = [last[t.pk] for t in topics if t.pk in last]
        first = max(today, goal.start_date)
        days = sum(
            (first + datetime.timedelta(days=offset)).weekday() in weekdays
            for offset in range((goal.target_date - first).days + 1)
        )
        result.append(
            Forecast(
                goal=goal,
                remaining=remaining,
                planned=sum(planned.get(t.pk, 0) for t in topics),
                finish_date=max(ends).astimezone(zone).date() if ends else None,
                needed_per_day=math.ceil(remaining / days / 5) * 5 if days else None,
                missed=sum(missed.get(t.pk, 0) for t in topics),
                has_surplus=any(
                    planned.get(t.pk, 0)
                    - chosen.get(t.pk, 0)
                    - max(0, t.estimated_minutes - done.get(t.pk, 0) - chosen.get(t.pk, 0))
                    >= scheduler.SHORTEST_SESSION
                    for t in topics
                ),
            )
        )
    return result


def needs_update(user, goal_forecasts):
    """True when making the timetable again would change it in a useful way."""
    # Work beyond the planning horizon is expected to be missing.
    horizon = local_today(user) + datetime.timedelta(days=scheduler.HORIZON_DAYS - 30)
    for item in goal_forecasts:
        if item.has_surplus:
            return True
        # Missed sessions have their own list, so they are no reason for this hint.
        if item.remaining > item.planned + item.missed and (
            item.finish_date is None or item.finish_date < horizon
        ):
            return True
    upcoming = StudySession.objects.filter(
        user=user, status=Status.PLANNED, starts_at__gt=timezone.now()
    )
    replaceable = upcoming.filter(is_locked=False)
    return (
        replaceable.exclude(goal__status=LearningGoal.Status.ACTIVE).exists()
        or replaceable.filter(
            kind=Kind.STUDY, topic__status=LearningTopic.Status.COMPLETED
        ).exists()
        or upcoming.exclude(study_day__limit_minutes=get_profile(user).daily_minutes).exists()
    )
