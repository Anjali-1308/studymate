"""Making and changing the timetable. The scheduling rules themselves are in scheduler.py."""

import datetime

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import User
from accounts.profile_services import get_availability, get_profile
from goals.models import LearningGoal, LearningTopic
from goals.selectors import active_goals
from goals.topic_services import set_status

from . import scheduler
from .exceptions import (
    NothingToPlan,
    SessionCompleted,
    SessionInPast,
    SessionOverlap,
    SessionPastMidnight,
    TopicNotActive,
)
from .models import StudyDay, StudySession
from .selectors import local_today, session_for_user, user_zone

Status = StudySession.Status
Kind = StudySession.Kind

# Older finished topics get no revision when a timetable is made again.
REVISE_IF_FINISHED_WITHIN = datetime.timedelta(days=14)

OVER_LIMIT = _("This day now has more study time than your daily limit.")
BEFORE_PREREQUISITE = _("This session is before a topic that should be studied first.")


@transaction.atomic
def generate_timetable(user):
    """Replace the future planned sessions and return the number of new ones.

    Completed sessions, sessions the learner added or changed, and the one running now stay.
    """
    _lock(user)
    zone, now = user_zone(user), timezone.now()
    limit = get_profile(user).daily_minutes
    goals = list(active_goals(user).prefetch_related("topics__prerequisite_links"))
    if not any(goal.topic_count for goal in goals):
        raise NothingToPlan

    StudySession.objects.filter(
        user=user, status=Status.PLANNED, is_locked=False, starts_at__gte=now
    ).delete()
    kept = [
        session
        for session in StudySession.objects.filter(user=user)
        if session.is_completed or session.ends_at > now
    ]
    plan = scheduler.make_plan(
        **_scheduler_input(goals, kept, zone=zone, today=local_today(user)),
        study_days={s.weekday: s.start_time for s in get_availability(user) if s.is_active},
        daily_limit=limit,
        now=now.astimezone(zone).replace(tzinfo=None),
    )
    days = _study_days(user, {item.start.date() for item in plan}, limit)
    StudyDay.objects.filter(user=user, date__gte=local_today(user)).update(limit_minutes=limit)
    StudySession.objects.bulk_create(
        StudySession(
            user=user,
            study_day=days[item.start.date()],
            goal_id=item.goal_id,
            topic_id=item.topic_id,
            kind=item.kind,
            starts_at=item.start.replace(tzinfo=zone),
            ends_at=item.end.replace(tzinfo=zone),
            minutes=item.minutes,
        )
        for item in plan
    )
    return len(plan)


@transaction.atomic
def add_session(user, *, topic, date, start_time, minutes):
    """Add the learner's own session. Returns it with a list of warnings."""
    _lock(user)
    if topic.goal.user_id != user.pk or topic.goal.status != LearningGoal.Status.ACTIVE:
        raise TopicNotActive
    done = topic.status == LearningTopic.Status.COMPLETED
    session = StudySession(
        user=user, goal=topic.goal, topic=topic, kind=Kind.REVISION if done else Kind.STUDY
    )
    return _place(session, date, start_time, minutes)


@transaction.atomic
def move_session(user, session_id, *, date, start_time, minutes):
    """Change the time or length. Returns the session with a list of warnings."""
    _lock(user)
    session = session_for_user(user, session_id)
    if session.is_completed:
        raise SessionCompleted
    return _place(session, date, start_time, minutes)


@transaction.atomic
def delete_session(user, session_id):
    _lock(user)
    session = session_for_user(user, session_id)
    if session.is_completed:
        raise SessionCompleted
    session.delete()


@transaction.atomic
def set_done(user, session_id, done):
    """Mark the session as done, or take that back. The topic itself is not completed."""
    _lock(user)
    session = session_for_user(user, session_id)
    if session.is_completed == done:
        return session
    session.status = Status.COMPLETED if done else Status.PLANNED
    session.completed_at = timezone.now() if done else None
    session.save()
    if done and session.topic.status == LearningTopic.Status.PENDING:
        set_status(user, session.goal_id, session.topic_id, LearningTopic.Status.IN_PROGRESS)
    return session


def _lock(user):
    """One timetable change at a time per user, so a double click cannot plan twice."""
    User.objects.select_for_update().get(pk=user.pk)


def _place(session, date, start_time, minutes):
    user = session.user
    zone = user_zone(user)
    local_start = datetime.datetime.combine(date, start_time)
    local_end = local_start + datetime.timedelta(minutes=minutes)
    if local_end > datetime.datetime.combine(date, datetime.time()) + datetime.timedelta(days=1):
        raise SessionPastMidnight
    start, end = local_start.replace(tzinfo=zone), local_end.replace(tzinfo=zone)
    if start < timezone.now():
        raise SessionInPast
    others = StudySession.objects.filter(user=user).exclude(pk=session.pk)
    if others.filter(starts_at__lt=end, ends_at__gt=start).exists():
        raise SessionOverlap

    limit = get_profile(user).daily_minutes
    session.study_day = _study_days(user, {date}, limit)[date]
    session.starts_at, session.ends_at, session.minutes = start, end, minutes
    session.is_locked = True
    session.save()

    warnings = []
    on_day = StudySession.objects.filter(user=user, study_day=session.study_day)
    if sum(on_day.values_list("minutes", flat=True)) > limit:
        warnings.append(OVER_LIMIT)
    first = session.topic.prerequisite_links.exclude(
        requires__status=LearningTopic.Status.COMPLETED
    ).values_list("requires_id", flat=True)
    if others.filter(topic_id__in=list(first), status=Status.PLANNED, ends_at__gt=start).exists():
        warnings.append(BEFORE_PREREQUISITE)
    return session, warnings


def _study_days(user, dates, limit):
    """The StudyDay for each date, created when missing."""
    known = set(StudyDay.objects.filter(user=user, date__in=dates).values_list("date", flat=True))
    StudyDay.objects.bulk_create(
        StudyDay(user=user, date=date, limit_minutes=limit) for date in sorted(dates - known)
    )
    return {day.date: day for day in StudyDay.objects.filter(user=user, date__in=dates)}


def _scheduler_input(goals, kept, *, zone, today):
    """Translate goals, topics and the sessions that stay into the scheduler's terms."""
    busy, used, goal_used, finished_at, revised = {}, {}, {}, {}, {}
    studied = {}
    for session in kept:
        start = session.starts_at.astimezone(zone).replace(tzinfo=None)
        end = session.ends_at.astimezone(zone).replace(tzinfo=None)
        date = start.date()
        if session.kind == Kind.REVISION:
            revised[session.topic_id] = revised.get(session.topic_id, 0) + 1
        else:
            studied[session.topic_id] = studied.get(session.topic_id, 0) + session.minutes
            finished_at[session.topic_id] = max(end, finished_at.get(session.topic_id, end))
        if date >= today:
            busy.setdefault(date, []).append((start, end))
            used[date] = used.get(date, 0) + session.minutes
            by_date = goal_used.setdefault(session.goal_id, {})
            by_date[date] = by_date.get(date, 0) + session.minutes

    plans = []
    for goal in goals:
        topics = list(goal.topics.all())
        completed = {t.pk for t in topics if t.status == LearningTopic.Status.COMPLETED}
        tasks, revisions = [], []
        for topic in topics:
            revision_days = scheduler.REVISION_AFTER_DAYS[revised.get(topic.pk, 0) :]
            remaining = topic.estimated_minutes - studied.get(topic.pk, 0)
            if topic.pk not in completed and remaining > 0:
                tasks.append(
                    scheduler.Task(
                        topic_id=topic.pk,
                        minutes=remaining,
                        priority=topic.priority,
                        sequence=topic.sequence,
                        requires=frozenset(
                            link.requires_id
                            for link in topic.prerequisite_links.all()
                            if link.requires_id not in completed
                        ),
                        revision_days=revision_days,
                    )
                )
                continue
            if topic.pk in completed:
                finished_on = topic.completed_at.astimezone(zone).date()
            else:
                finished_on = finished_at[topic.pk].date()
            if finished_on >= today - REVISE_IF_FINISHED_WITHIN:
                revisions += [
                    (max(today, finished_on + datetime.timedelta(days=days)), topic.pk)
                    for days in revision_days
                ]
        plans.append(
            scheduler.GoalPlan(
                goal_id=goal.pk,
                start_date=goal.start_date,
                target_date=goal.target_date,
                daily_minutes=goal.daily_minutes,
                tasks=tasks,
                revisions=revisions,
                used=goal_used.get(goal.pk, {}),
            )
        )
    return {"goals": plans, "busy": busy, "used": used, "finished_at": finished_at}
