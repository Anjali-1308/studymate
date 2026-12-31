"""Decides what to study when. Plain Python without Django, so every rule is easy to test.

All times are local to the learner and have no timezone.

Rules:
- Only on study days, from that day's start time, and never past midnight.
- Never more than the daily limit, nor more than a goal's own daily minutes.
- Sessions are at most 15 minutes, with a short break between them.
- Goals take turns. Within a goal, a topic is finished before the next one starts.
- A topic waits for its prerequisites. Then priority decides, then the learner's order.
- A finished topic is revised after 2 and 7 days, but not after the target date.
"""

import datetime
from dataclasses import dataclass, field

SESSION_MINUTES = 15
SHORTEST_SESSION = 5
BREAK_MINUTES = 5
REVISION_MINUTES = 15
REVISION_AFTER_DAYS = (2, 7)
HORIZON_DAYS = 366

STUDY = "study"
REVISION = "revision"


@dataclass
class Task:
    topic_id: int
    minutes: int
    priority: int = 2
    sequence: int = 0
    requires: frozenset = frozenset()
    revision_days: tuple = REVISION_AFTER_DAYS

    def __post_init__(self):
        # Sessions last 5, 10 or 15 minutes, so no session is ever just a minute or two.
        self.minutes += -self.minutes % SHORTEST_SESSION


@dataclass
class GoalPlan:
    goal_id: int
    start_date: datetime.date
    target_date: datetime.date
    daily_minutes: int
    tasks: list
    revisions: list = field(default_factory=list)  # (due date, topic id)
    used: dict = field(default_factory=dict)  # date: minutes of sessions that stay
    current: Task | None = None

    def next_revision(self, date):
        self.revisions = sorted(item for item in self.revisions if date <= self.target_date)
        if self.revisions and self.revisions[0][0] <= date:
            return self.revisions[0]
        return None

    def next_task(self, moment, finished_at):
        if self.current is None:
            waiting = {task.topic_id for task in self.tasks}
            ready = [
                task
                for task in self.tasks
                if not task.requires & waiting
                and all(finished_at.get(topic_id, moment) <= moment for topic_id in task.requires)
            ]
            if not ready:
                return None
            self.current = min(ready, key=lambda t: (-t.priority, t.sequence, t.topic_id))
        return self.current


@dataclass(frozen=True)
class PlannedSession:
    goal_id: int
    topic_id: int
    kind: str
    start: datetime.datetime
    minutes: int

    @property
    def end(self):
        return self.start + datetime.timedelta(minutes=self.minutes)


def make_plan(goals, *, study_days, daily_limit, now, busy=None, used=None, finished_at=None):
    """Return the new sessions in time order.

    study_days: {weekday: start time}, only for days the learner studies.
    busy, used: {date: [(start, end)]} and {date: minutes} of sessions that stay as they are.
    finished_at: {topic id: end of its last session that stays}.
    """
    busy, used = busy or {}, used or {}
    finished_at = dict(finished_at or {})
    sessions = []
    for offset in range(HORIZON_DAYS):
        if not any(goal.tasks or goal.revisions for goal in goals):
            break
        date = now.date() + datetime.timedelta(days=offset)
        if date.weekday() not in study_days:
            continue
        moment = datetime.datetime.combine(date, study_days[date.weekday()])
        if offset == 0:
            moment = max(moment, _round_up(now))
            if moment.date() != date:
                continue  # Almost midnight: start tomorrow.
        _fill_day(
            goals,
            sessions,
            moment=moment,
            room=daily_limit - used.get(date, 0),
            busy=sorted(busy.get(date, [])),
            finished_at=finished_at,
        )
    return sessions


@dataclass(frozen=True)
class SlotRequest:
    key: int
    minutes: int
    priority: int
    planned_at: datetime.datetime
    last_date: datetime.date | None = None


def find_slots(requests, *, study_days, daily_limit, now, busy=None, used=None):
    """Free times for missed sessions: {key: start}. Requests without a free time are left out.

    High priority first, then the oldest. No day gets more than the daily limit.
    """
    busy = {date: list(items) for date, items in (busy or {}).items()}
    used = dict(used or {})
    slots = {}
    for request in sorted(requests, key=lambda r: (-r.priority, r.planned_at, r.key)):
        length = datetime.timedelta(minutes=request.minutes)
        for offset in range(HORIZON_DAYS):
            date = now.date() + datetime.timedelta(days=offset)
            if request.last_date and date > request.last_date:
                break
            if date.weekday() not in study_days:
                continue
            if used.get(date, 0) + request.minutes > daily_limit:
                continue
            moment = datetime.datetime.combine(date, study_days[date.weekday()])
            if offset == 0:
                moment = max(moment, _round_up(now))
            start = _free_start(moment, request.minutes, sorted(busy.get(date, [])))
            midnight = datetime.datetime.combine(date, datetime.time())
            if start + length > midnight + datetime.timedelta(days=1):
                continue
            slots[request.key] = start
            busy.setdefault(date, []).append((start, start + length))
            used[date] = used.get(date, 0) + request.minutes
            break
    return slots


def _fill_day(goals, sessions, *, moment, room, busy, finished_at):
    date = moment.date()
    midnight = datetime.datetime.combine(date, datetime.time()) + datetime.timedelta(days=1)
    spent = {goal.goal_id: goal.used.get(date, 0) for goal in goals}
    while room >= SHORTEST_SESSION:
        choice = _choose(goals, spent, moment, finished_at)
        if choice is None:
            # A topic may become free after a session that stays, later today.
            later = [end for _, end in busy if end > moment]
            if not later:
                return
            moment = min(later)
            continue
        goal, task, topic_id = choice
        wanted = task.minutes if task else REVISION_MINUTES
        minutes = min(wanted, SESSION_MINUTES, room, goal.daily_minutes - spent[goal.goal_id])
        minutes -= minutes % SHORTEST_SESSION
        start = _free_start(moment, minutes, busy)
        end = start + datetime.timedelta(minutes=minutes)
        if end > midnight:
            return
        kind = STUDY if task else REVISION
        sessions.append(PlannedSession(goal.goal_id, topic_id, kind, start, minutes))
        room -= minutes
        spent[goal.goal_id] += minutes
        moment = end + datetime.timedelta(minutes=BREAK_MINUTES)
        if task is None:
            goal.revisions.pop(0)
            continue
        task.minutes -= minutes
        if task.minutes <= 0:
            goal.tasks.remove(task)
            goal.current = None
            finished_at[topic_id] = max(end, finished_at.get(topic_id, end))
            done_on = finished_at[topic_id].date()
            goal.revisions += [
                (done_on + datetime.timedelta(days=days), topic_id) for days in task.revision_days
            ]


def _choose(goals, spent, moment, finished_at):
    """The goal that has had the smallest part of its daily minutes, so goals alternate."""
    date = moment.date()
    options = []
    for goal in goals:
        left = goal.daily_minutes - spent[goal.goal_id]
        if date < goal.start_date or left < SHORTEST_SESSION:
            continue
        if revision := goal.next_revision(date):
            option = (goal, None, revision[1])
        elif task := goal.next_task(moment, finished_at):
            option = (goal, task, task.topic_id)
        else:
            continue
        share = spent[goal.goal_id] / goal.daily_minutes
        options.append(((share, goal.target_date, goal.goal_id), option))
    return min(options, key=lambda item: item[0])[1] if options else None


def _free_start(moment, minutes, busy):
    """The first start from this moment that keeps a break to sessions that stay."""
    length = datetime.timedelta(minutes=minutes)
    pause = datetime.timedelta(minutes=BREAK_MINUTES)
    for start, end in busy:
        if moment < end + pause and moment + length > start - pause:
            moment = end + pause
    return moment


def _round_up(moment):
    """The next full five minutes."""
    moment = moment.replace(tzinfo=None)
    extra = datetime.timedelta(
        minutes=moment.minute % 5, seconds=moment.second, microseconds=moment.microsecond
    )
    return moment if not extra else moment - extra + datetime.timedelta(minutes=5)
