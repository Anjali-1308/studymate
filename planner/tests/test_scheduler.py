"""The scheduling rules, tested without a database."""

import datetime
import random
from unittest import TestCase

from planner.scheduler import GoalPlan, SlotRequest, Task, find_slots, make_plan

MONDAY = datetime.date(2027, 1, 4)
MORNING = datetime.datetime(2027, 1, 4, 8, 0)
EVERY_DAY = {weekday: datetime.time(18, 0) for weekday in range(7)}


def goal(*tasks, goal_id=1, daily=60, start=MONDAY, days=60, **options):
    target = start + datetime.timedelta(days=days)
    return GoalPlan(goal_id, start, target, daily, list(tasks), **options)


def plan(*goals, limit=60, now=MORNING, study_days=EVERY_DAY, **options):
    return make_plan(list(goals), study_days=study_days, daily_limit=limit, now=now, **options)


def study(sessions):
    return [session for session in sessions if session.kind == "study"]


class SchedulerTests(TestCase):
    def test_a_topic_becomes_short_sessions_with_breaks(self):
        sessions = study(plan(goal(Task(1, 40))))
        self.assertEqual([session.minutes for session in sessions], [15, 15, 10])
        self.assertEqual(
            [session.start.strftime("%H:%M") for session in sessions], ["18:00", "18:20", "18:40"]
        )

    def test_daily_limit_and_study_days(self):
        days = {0: datetime.time(18, 0), 2: datetime.time(7, 30)}
        sessions = study(plan(goal(Task(1, 90)), limit=30, study_days=days))
        dates = [session.start.date() for session in sessions]
        self.assertEqual(dates.count(MONDAY), 2)
        self.assertEqual({date.weekday() for date in dates}, {0, 2})
        self.assertEqual(sessions[2].start.time(), datetime.time(7, 30))

    def test_goals_take_turns(self):
        sessions = plan(
            goal(Task(1, 60), daily=30), goal(Task(2, 60), goal_id=2, daily=30), limit=60
        )
        self.assertEqual([session.goal_id for session in sessions[:4]], [1, 2, 1, 2])

    def test_prerequisites_then_priority_then_order(self):
        sessions = study(
            plan(
                goal(
                    Task(1, 15, priority=1, sequence=1),
                    Task(2, 15, priority=3, sequence=2, requires=frozenset({4})),
                    Task(3, 15, priority=2, sequence=3),
                    Task(4, 15, priority=2, sequence=4),
                )
            )
        )
        self.assertEqual([session.topic_id for session in sessions], [3, 4, 2, 1])

    def test_revision_after_two_and_seven_days(self):
        sessions = plan(goal(Task(1, 15)))
        revisions = [session.start.date() for session in sessions if session.kind == "revision"]
        self.assertEqual(
            revisions, [MONDAY + datetime.timedelta(days=2), MONDAY + datetime.timedelta(days=7)]
        )

    def test_no_revision_after_the_target_date(self):
        self.assertEqual(len(plan(goal(Task(1, 15), days=3))), 2)

    def test_work_continues_after_the_target_date(self):
        sessions = study(plan(goal(Task(1, 90), daily=15, days=2), limit=15))
        self.assertEqual(sum(session.minutes for session in sessions), 90)

    def test_today_starts_from_now_and_midnight_is_never_crossed(self):
        late = {weekday: datetime.time(23, 30) for weekday in range(7)}
        sessions = study(
            plan(goal(Task(1, 60)), study_days=late, now=MORNING.replace(hour=23, minute=32))
        )
        self.assertEqual(sessions[0].start, datetime.datetime(2027, 1, 4, 23, 35))
        for session in sessions:
            midnight = datetime.datetime.combine(session.start.date(), datetime.time())
            self.assertLessEqual(session.end, midnight + datetime.timedelta(days=1))
        almost = MORNING.replace(hour=23, minute=58)
        self.assertGreater(plan(goal(Task(1, 15)), now=almost)[0].start.date(), MONDAY)

    def test_sessions_that_stay_are_respected(self):
        start = datetime.datetime(2027, 1, 4, 18, 10)
        busy = {MONDAY: [(start, start + datetime.timedelta(minutes=15))]}
        sessions = plan(
            goal(Task(1, 60), used={MONDAY: 15}), limit=30, busy=busy, used={MONDAY: 15}
        )
        self.assertEqual(sessions[0].start, datetime.datetime(2027, 1, 4, 18, 30))
        self.assertEqual(sum(s.minutes for s in sessions if s.start.date() == MONDAY), 15)

    def test_future_goal_waits_for_its_start_date(self):
        start = MONDAY + datetime.timedelta(days=5)
        self.assertEqual(plan(goal(Task(1, 15), start=start))[0].start.date(), start)

    def test_random_plans_never_break_the_rules(self):
        for seed in range(150):
            rng = random.Random(seed)
            limit = rng.choice([15, 25, 45, 90])
            goals, required = [], {}
            for goal_id in range(rng.randint(1, 3)):
                tasks = []
                for number in range(rng.randint(1, 8)):
                    topic_id = goal_id * 100 + number
                    required[topic_id] = frozenset(
                        task.topic_id for task in tasks if rng.random() < 0.3
                    )
                    tasks.append(
                        Task(
                            topic_id, rng.randint(5, 120), rng.randint(1, 3), 0, required[topic_id]
                        )
                    )
                goals.append(goal(*tasks, goal_id=goal_id, daily=rng.choice([10, 30, 60])))
            with self.subTest(seed=seed):
                self.check(plan(*goals, limit=limit), limit, required)

    def check(self, sessions, limit, required):
        per_day, last_end, first_start = {}, {}, {}
        for before, after in zip(sessions, sessions[1:], strict=False):
            self.assertLess(before.end, after.start)
        for session in sessions:
            self.assertIn(session.minutes, (5, 10, 15))
            date = session.start.date()
            per_day[date] = per_day.get(date, 0) + session.minutes
        for session in study(sessions):
            last_end[session.topic_id] = session.end
            first_start.setdefault(session.topic_id, session.start)
        self.assertLessEqual(max(per_day.values()), limit)
        self.assertEqual(set(last_end), set(required))
        for topic_id, before in required.items():
            for needed in before:
                self.assertLess(last_end[needed], first_start[topic_id])


class FindSlotsTests(TestCase):
    def find(self, *requests, limit=30, **options):
        return find_slots(requests, study_days=EVERY_DAY, daily_limit=limit, now=MORNING, **options)

    def request(self, key, minutes=15, priority=2, **options):
        planned_at = MORNING - datetime.timedelta(days=10 - key)
        return SlotRequest(key, minutes, priority, planned_at, **options)

    def test_high_priority_first_and_never_over_the_limit(self):
        slots = self.find(self.request(1), self.request(2), self.request(3, priority=3))
        self.assertEqual(slots[3], datetime.datetime(2027, 1, 4, 18, 0))
        self.assertEqual(slots[1], datetime.datetime(2027, 1, 4, 18, 20))
        self.assertEqual(slots[2].date(), MONDAY + datetime.timedelta(days=1))

    def test_full_days_and_busy_times_are_skipped(self):
        start = datetime.datetime(2027, 1, 5, 18, 0)
        busy = {start.date(): [(start, start + datetime.timedelta(minutes=15))]}
        slots = self.find(self.request(1), busy=busy, used={MONDAY: 30, start.date(): 15})
        self.assertEqual(slots[1], datetime.datetime(2027, 1, 5, 18, 20))

    def test_no_time_before_the_last_date(self):
        request = self.request(1, last_date=MONDAY)
        self.assertEqual(self.find(request, used={MONDAY: 30}), {})
        self.assertEqual(self.find(self.request(1, minutes=60)), {})
