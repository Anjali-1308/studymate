"""Making and changing the timetable. The scheduling rules themselves are in scheduler.py."""

import datetime
from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import User
from accounts.profile_services import get_availability, get_profile
from gamification.services import award_session, revoke_session
from goals.models import LearningGoal, LearningTopic
from goals.selectors import active_goals
from goals.topic_services import set_status
from progress.models import StudyActivityLog
from progress.services import record_activity, remove_activity

from . import scheduler
from .exceptions import (
    NothingToPlan,
    NotMissed,
    SessionCompleted,
    SessionInPast,
    SessionMissed,
    SessionOverlap,
    SessionPastMidnight,
    SlotTaken,
    TopicNotActive,
)
from .models import RescheduleHistory, StudyDay, StudySession
from .selectors import local_today, open_missed_sessions, session_for_user, user_zone

Status = StudySession.Status
Kind = StudySession.Kind

# Older finished topics get no revision when a timetable is made again.
REVISE_IF_FINISHED_WITHIN = datetime.timedelta(days=14)

# A timer that runs longer was most likely forgotten.
TIMER_EXPIRES = datetime.timedelta(hours=12)

OVER_LIMIT = _("This day now has more study time than your daily limit.")
BEFORE_PREREQUISITE = _("This session is before a topic that should be studied first.")


@transaction.atomic
def generate_timetable(user):
    """Replace the future planned sessions and return the number of new ones.

    Completed sessions, sessions the learner added or changed, and the one running now stay.
    """
    _lock(user)
    mark_missed(user)
    zone, now = user_zone(user), timezone.now()
    limit = get_profile(user).daily_minutes
    goals = list(active_goals(user).prefetch_related("topics__prerequisite_links"))
    if not any(goal.topic_count for goal in goals):
        raise NothingToPlan

    StudySession.objects.filter(
        user=user, status=Status.PLANNED, is_locked=False, starts_at__gte=now
    ).delete()
    # The new timetable includes the work of missed sessions, so they need no decision.
    RescheduleHistory.objects.bulk_create(
        RescheduleHistory(
            session=session,
            status=RescheduleHistory.Status.REPLACED,
            old_start=session.starts_at,
        )
        for session in open_missed_sessions(user)
    )
    kept = _sessions_that_stay(user, now)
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
    _check_planned(session)
    return _place(session, date, start_time, minutes)


@transaction.atomic
def delete_session(user, session_id):
    _lock(user)
    session = session_for_user(user, session_id)
    _check_planned(session)
    session.delete()


@transaction.atomic
def set_done(user, session_id, done, *, studied_minutes=None):
    """Mark the session as done, or take that back. The topic itself is not completed.

    studied_minutes is what the learner really did; without it the planned length counts.
    """
    _lock(user)
    session = session_for_user(user, session_id)
    if session.is_completed == done:
        return session
    if done:
        session.status = Status.COMPLETED
        session.completed_at = timezone.now()
        session.studied_minutes = studied_minutes or session.minutes
        if session.is_extra:
            session.ends_at = session.starts_at + datetime.timedelta(
                minutes=session.studied_minutes
            )
    else:
        session.status = Status.PLANNED
        session.completed_at = session.studied_minutes = session.started_at = None
    session.save()
    event_key = f"session:{session.pk}"
    if done:
        _topic_in_progress(user, session.topic)
        record_activity(
            user,
            kind=StudyActivityLog.Kind.SESSION,
            event_key=event_key,
            topic=session.topic,
            minutes=session.studied_minutes,
        )
        award_session(user, session.pk, session.studied_minutes)
    else:
        remove_activity(user, event_key)
        revoke_session(user, session.pk)
    return session


# --- Studying: any length, and as often as the learner likes ----------------------


@transaction.atomic
def start_study(user, session_id):
    """Start the timer of a session. Starting twice keeps the first time."""
    _lock(user)
    session = session_for_user(user, session_id)
    if session.is_completed:
        raise SessionCompleted
    if session.started_at is None or session.is_missed:
        session.status = Status.PLANNED
        session.started_at = timezone.now()
        session.save()
        _topic_in_progress(user, session.topic)
    return session


@transaction.atomic
def study_now(user, topic):
    """Start an extra session at once, also for a topic that is already finished."""
    _lock(user)
    if topic.goal.user_id != user.pk:
        raise TopicNotActive
    now = timezone.now()
    running = StudySession.objects.filter(
        user=user, topic=topic, status=Status.PLANNED, started_at__gte=now - TIMER_EXPIRES
    ).first()
    if running:
        return running
    today = local_today(user)
    done = topic.status == LearningTopic.Status.COMPLETED
    session = StudySession.objects.create(
        user=user,
        study_day=_study_days(user, {today}, get_profile(user).daily_minutes)[today],
        goal=topic.goal,
        topic=topic,
        kind=Kind.REVISION if done else Kind.STUDY,
        starts_at=now,
        ends_at=now + datetime.timedelta(minutes=scheduler.SESSION_MINUTES),
        minutes=scheduler.SESSION_MINUTES,
        is_locked=True,
        is_extra=True,
        started_at=now,
    )
    _topic_in_progress(user, topic)
    return session


# --- Missed sessions ---------------------------------------------------------------


def mark_missed(user=None):
    """Mark planned sessions whose time has passed. Without a user, for everyone."""
    now = timezone.now()
    past = StudySession.objects.filter(status=Status.PLANNED, ends_at__lte=now).exclude(
        started_at__gte=now - TIMER_EXPIRES
    )
    if user is not None:
        past = past.filter(user=user)
    # An extra session that was never saved was no plan, so nothing was missed.
    past.filter(is_extra=True).delete()
    return past.filter(is_extra=False).update(status=Status.MISSED, started_at=None)


@dataclass
class Suggestion:
    session: StudySession
    start: datetime.datetime | None  # None when no free time was found


def suggestions(user):
    """A free time for every open missed session. Nothing is saved."""
    zone, now = user_zone(user), timezone.now()
    missed = list(open_missed_sessions(user))
    if not missed:
        return []
    busy, used = {}, {}
    today = local_today(user)
    for session in _sessions_that_stay(user, now):
        start = session.starts_at.astimezone(zone).replace(tzinfo=None)
        if start.date() >= today:
            end = session.ends_at.astimezone(zone).replace(tzinfo=None)
            busy.setdefault(start.date(), []).append((start, end))
            used[start.date()] = used.get(start.date(), 0) + session.counted_minutes
    slots = scheduler.find_slots(
        [
            scheduler.SlotRequest(
                key=session.pk,
                minutes=session.minutes,
                priority=session.topic.priority,
                planned_at=session.starts_at,
                last_date=session.goal.target_date if session.kind == Kind.REVISION else None,
            )
            for session in missed
        ],
        study_days={s.weekday: s.start_time for s in get_availability(user) if s.is_active},
        daily_limit=get_profile(user).daily_minutes,
        now=now.astimezone(zone).replace(tzinfo=None),
        busy=busy,
        used=used,
    )
    return [
        Suggestion(session, slots[session.pk].replace(tzinfo=zone) if session.pk in slots else None)
        for session in missed
    ]


@transaction.atomic
def accept_suggestion(user, session_id, start):
    """Accept the time that was shown. It must still be the suggested one."""
    _lock(user)
    session = _open_missed(user, session_id)
    for suggestion in suggestions(user):
        if suggestion.session == session and suggestion.start == start:
            return _move_missed(session, start, RescheduleHistory.Status.ACCEPTED)[0]
    raise SlotTaken


@transaction.atomic
def accept_all_suggestions(user):
    """Accept every suggestion and return how many sessions got a new time."""
    _lock(user)
    found = [item for item in suggestions(user) if item.start]
    for item in found:
        _move_missed(item.session, item.start, RescheduleHistory.Status.ACCEPTED)
    return len(found)


@transaction.atomic
def reschedule(user, session_id, *, date, start_time, minutes):
    """Give a missed session a time of the learner's choice. Returns it with warnings."""
    _lock(user)
    session = _open_missed(user, session_id)
    start = datetime.datetime.combine(date, start_time, tzinfo=user_zone(user))
    return _move_missed(session, start, RescheduleHistory.Status.EDITED, minutes=minutes)


@transaction.atomic
def reject_suggestion(user, session_id):
    """The learner does not want this session again."""
    _lock(user)
    session = _open_missed(user, session_id)
    RescheduleHistory.objects.create(
        session=session, status=RescheduleHistory.Status.REJECTED, old_start=session.starts_at
    )


def _open_missed(user, session_id):
    session = session_for_user(user, session_id)
    if not open_missed_sessions(user).filter(pk=session.pk).exists():
        raise NotMissed
    return session


def _move_missed(session, start, status, *, minutes=None):
    """Plan a new session. The missed one stays as a record."""
    new = StudySession(user=session.user, goal=session.goal, topic=session.topic, kind=session.kind)
    new, warnings = _place(new, start.date(), start.time(), minutes or session.minutes)
    RescheduleHistory.objects.create(
        session=session,
        new_session=new,
        status=status,
        old_start=session.starts_at,
        new_start=new.starts_at,
    )
    return new, warnings


# --- Helpers -----------------------------------------------------------------------


def _check_planned(session):
    if session.is_completed:
        raise SessionCompleted
    if session.is_missed:
        raise SessionMissed


def _topic_in_progress(user, topic):
    if topic.status == LearningTopic.Status.PENDING:
        set_status(user, topic.goal_id, topic.pk, LearningTopic.Status.IN_PROGRESS)


def _sessions_that_stay(user, now):
    """Completed sessions and everything that is still ahead or running."""
    return [
        session
        for session in StudySession.objects.filter(user=user).exclude(status=Status.MISSED)
        if session.is_completed
        or session.ends_at > now
        or (session.started_at and session.started_at >= now - TIMER_EXPIRES)
    ]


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
    others = (
        StudySession.objects.filter(user=user).exclude(pk=session.pk).exclude(status=Status.MISSED)
    )
    if others.filter(starts_at__lt=end, ends_at__gt=start).exists():
        raise SessionOverlap

    limit = get_profile(user).daily_minutes
    session.study_day = _study_days(user, {date}, limit)[date]
    session.starts_at, session.ends_at, session.minutes = start, end, minutes
    session.is_locked = True
    session.save()

    warnings = []
    on_day = StudySession.objects.filter(user=user, study_day=session.study_day)
    if sum(other.counted_minutes for other in on_day) > limit:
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
            studied[session.topic_id] = studied.get(session.topic_id, 0) + session.counted_minutes
            finished_at[session.topic_id] = max(end, finished_at.get(session.topic_id, end))
        if date >= today:
            busy.setdefault(date, []).append((start, end))
            used[date] = used.get(date, 0) + session.counted_minutes
            by_date = goal_used.setdefault(session.goal_id, {})
            by_date[date] = by_date.get(date, 0) + session.counted_minutes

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
