import datetime
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.profile_services import set_language
from goals import services as goal_services
from goals import topic_services
from planner import services
from planner.exceptions import (
    NotMissed,
    SessionCompleted,
    SessionInPast,
    SessionMissed,
    SlotTaken,
    TopicNotActive,
)
from planner.models import RescheduleHistory, StudySession
from planner.selectors import forecasts, needs_update, open_missed_sessions

from .test_timetable import INDIA, SIX, PlannerTestMixin

Status = StudySession.Status


class MissedTestMixin(PlannerTestMixin):
    def miss(self, topic=None, *, days=1, minutes=15, user=None, **changes):
        """A planned session whose time has passed."""
        topic = topic or self.first
        user = user or self.user
        start = timezone.now() - datetime.timedelta(days=days, minutes=topic.pk % 50)
        date = start.astimezone(INDIA).date()
        day = services._study_days(user, {date}, 60)[date]
        return StudySession.objects.create(
            user=user,
            study_day=day,
            goal=topic.goal,
            topic=topic,
            starts_at=start,
            ends_at=start + datetime.timedelta(minutes=minutes),
            minutes=minutes,
            **changes,
        )

    def marked(self, *args, **options):
        session = self.miss(*args, **options)
        services.mark_missed(session.user)
        session.refresh_from_db()
        return session

    def suggested(self, session):
        return next(s.start for s in services.suggestions(session.user) if s.session == session)


class MarkMissedTests(MissedTestMixin, TestCase):
    def test_only_past_planned_sessions_are_missed(self):
        past = self.miss()
        done = self.miss(self.second, status=Status.COMPLETED)
        future, _ = self.add_own()
        services.mark_missed(self.user)
        for session, status in ((past, "missed"), (done, "completed"), (future, "planned")):
            session.refresh_from_db()
            self.assertEqual(session.status, status)

    def test_running_timer_is_not_missed_but_a_forgotten_one_is(self):
        now = timezone.now()
        running = self.miss(started_at=now - datetime.timedelta(hours=1))
        forgotten = self.miss(self.second, started_at=now - datetime.timedelta(hours=20))
        services.mark_missed(self.user)
        running.refresh_from_db()
        forgotten.refresh_from_db()
        self.assertEqual((running.status, forgotten.status), ("planned", "missed"))

    def test_abandoned_extra_session_disappears(self):
        self.miss(is_extra=True, started_at=timezone.now() - datetime.timedelta(hours=20))
        services.mark_missed(self.user)
        self.assertFalse(StudySession.objects.exists())

    def test_command_marks_everyone_and_pages_only_the_user(self):
        goal = self.make_planned_goal(self.other)
        theirs = self.miss(self.add("Private", goal=goal, user=self.other), user=self.other)
        mine = self.miss()
        self.client.get("/dashboard/")
        theirs.refresh_from_db()
        mine.refresh_from_db()
        self.assertEqual((theirs.status, mine.status), ("planned", "missed"))
        call_command("mark_missed_sessions", stdout=StringIO())
        theirs.refresh_from_db()
        self.assertEqual(theirs.status, "missed")


class RescheduleTests(MissedTestMixin, TestCase):
    def test_nothing_changes_before_the_learner_agrees(self):
        session = self.marked()
        self.assertIsNotNone(self.suggested(session))
        self.client.get("/timetable/")
        self.assertEqual(StudySession.objects.count(), 1)
        self.assertFalse(RescheduleHistory.objects.exists())

    def test_accept_creates_one_new_session_and_a_record(self):
        session = self.marked()
        start = self.suggested(session)
        new = services.accept_suggestion(self.user, session.pk, start)
        self.assertEqual((new.starts_at, new.topic, new.minutes), (start, self.first, 15))
        self.assertGreater(new.starts_at, timezone.now())
        record = session.reschedule
        self.assertEqual((record.status, record.new_session), ("accepted", new))
        self.assertEqual((record.old_start, record.new_start), (session.starts_at, start))
        session.refresh_from_db()
        self.assertEqual(session.status, "missed")
        with self.assertRaises(NotMissed):
            services.accept_suggestion(self.user, session.pk, start)
        self.assertEqual(StudySession.objects.count(), 2)

    def test_only_the_suggested_time_can_be_accepted(self):
        session = self.marked()
        wrong = self.suggested(session) + datetime.timedelta(minutes=5)
        for start in (wrong, None):
            with self.assertRaises(SlotTaken):
                services.accept_suggestion(self.user, session.pk, start)

    def test_accept_all_respects_the_daily_limit(self):
        for number in range(6):
            topic = self.add(f"Topic {number}")
            self.miss(topic, days=number + 1)
        services.mark_missed(self.user)
        self.assertEqual(services.accept_all_suggestions(self.user), 6)
        self.assertEqual(services.accept_all_suggestions(self.user), 0)
        planned = StudySession.objects.filter(status=Status.PLANNED)
        totals = {}
        for session in planned:
            date = session.starts_at.astimezone(INDIA).date()
            totals[date] = totals.get(date, 0) + session.minutes
        self.assertEqual(sum(totals.values()), 90)
        self.assertLessEqual(max(totals.values()), 60)

    def test_own_time_and_rejection(self):
        session = self.marked()
        with self.assertRaises(SessionInPast):
            services.reschedule(
                self.user, session.pk, date=datetime.date(2020, 1, 1), start_time=SIX, minutes=15
            )
        new, warnings = services.reschedule(
            self.user, session.pk, date=self.start, start_time=SIX, minutes=40
        )
        self.assertEqual((new.minutes, warnings), (40, []))
        self.assertEqual(session.reschedule.status, "edited")

        other = self.marked(self.second, days=2)
        services.reject_suggestion(self.user, other.pk)
        self.assertEqual(other.reschedule.status, "rejected")
        self.assertEqual(services.suggestions(self.user), [])

    def test_new_timetable_settles_missed_sessions(self):
        session = self.marked()
        services.generate_timetable(self.user)
        self.assertEqual(session.reschedule.status, "replaced")
        self.assertEqual(services.suggestions(self.user), [])
        self.assertEqual(self.forecast().planned, 75)

    def test_finished_topics_and_paused_goals_need_no_new_time(self):
        self.marked()
        self.marked(self.second, days=2)
        topic_services.set_status(self.user, self.goal.pk, self.first.pk, "completed")
        self.assertEqual(open_missed_sessions(self.user).get().topic, self.second)
        goal_services.change_status(self.user, self.goal.pk, "pause")
        self.assertFalse(open_missed_sessions(self.user).exists())

    def test_missed_session_can_still_be_marked_done(self):
        session = self.marked()
        with self.assertRaises(SessionMissed):
            services.delete_session(self.user, session.pk)
        services.set_done(self.user, session.pk, True)
        self.assertEqual(services.suggestions(self.user), [])
        self.assertEqual(self.forecast().remaining, 60)

    def test_missed_minutes_do_not_fill_the_day(self):
        self.assertEqual(self.marked().counted_minutes, 0)


class StudyTimerTests(MissedTestMixin, TestCase):
    def test_longer_and_shorter_study_counts_as_it_was(self):
        session, _ = self.add_own()
        services.start_study(self.user, session.pk)
        services.set_done(self.user, session.pk, True, studied_minutes=40)
        self.assertEqual(self.forecast().remaining, 35)
        again = services.study_now(self.user, self.first)
        services.set_done(self.user, again.pk, True, studied_minutes=3)
        self.assertEqual(self.forecast().remaining, 32)

    def test_studying_more_shortens_the_timetable(self):
        services.generate_timetable(self.user)
        self.assertFalse(needs_update(self.user, forecasts(self.user)))
        session = self.study(self.first)[0]
        services.set_done(self.user, session.pk, True, studied_minutes=45)
        self.assertTrue(needs_update(self.user, forecasts(self.user)))
        services.generate_timetable(self.user)
        self.assertEqual(self.study(self.first), [StudySession.objects.get(pk=session.pk)])
        self.assertFalse(needs_update(self.user, forecasts(self.user)))

    def test_starting_twice_keeps_the_first_time(self):
        session, _ = self.add_own()
        first = services.start_study(self.user, session.pk).started_at
        self.assertEqual(services.start_study(self.user, session.pk).started_at, first)
        self.first.refresh_from_db()
        self.assertEqual(self.first.status, "in_progress")
        services.set_done(self.user, session.pk, True)
        with self.assertRaises(SessionCompleted):
            services.start_study(self.user, session.pk)

    def test_repeat_as_often_as_wanted(self):
        topic_services.set_status(self.user, self.goal.pk, self.first.pk, "completed")
        self.first.refresh_from_db()
        for _ in range(3):
            session = services.study_now(self.user, self.first)
            self.assertEqual(session.kind, "revision")
            self.assertEqual(services.study_now(self.user, self.first), session)
            services.set_done(self.user, session.pk, True, studied_minutes=20)
        self.assertEqual(StudySession.objects.filter(status=Status.COMPLETED).count(), 3)
        self.first.refresh_from_db()
        self.assertEqual(self.first.status, "completed")

    def test_only_own_topics(self):
        goal = self.make_planned_goal(self.other)
        with self.assertRaises(TopicNotActive):
            services.study_now(self.user, self.add("Private", goal=goal, user=self.other))


class StudyPageTests(MissedTestMixin, TestCase):
    def test_study_and_repeat_from_the_pages(self):
        url = f"/timetable/study-now/{self.goal.pk}/{self.first.pk}/"
        self.assertContains(self.client.get(f"/goals/{self.goal.pk}/"), url)
        response = self.client.post(url, follow=True)
        self.assertContains(response, 'id="study-timer"')
        session = StudySession.objects.get()
        page = f"/timetable/sessions/{session.pk}/study/"
        StudySession.objects.update(
            started_at=timezone.now() - datetime.timedelta(minutes=25, seconds=10)
        )
        self.assertContains(self.client.get(page), 'value="25"')
        self.assertContains(self.client.post(page, {"minutes": 0}), "invalid-feedback")
        response = self.client.post(page, {"action": "finish", "minutes": 25}, follow=True)
        self.assertContains(response, "You studied for 25 minutes.")
        self.assertContains(response, "Study it again")
        self.client.post(url)
        self.assertEqual(StudySession.objects.count(), 2)

    def test_planned_session_starts_with_a_button(self):
        session, _ = self.add_own()
        page = f"/timetable/sessions/{session.pk}/study/"
        self.assertNotContains(self.client.get(page), "study-timer")
        self.client.get(page)
        response = self.client.post(page, {"action": "start"}, follow=True)
        self.assertContains(response, "study-timer")

    def test_missed_list(self):
        session = self.marked()
        self.assertContains(self.client.get("/dashboard/"), "Missed sessions: 1.")
        page = self.client.get("/timetable/")
        self.assertContains(page, "Yes, move it")
        start = page.context["suggestions"][0].start.isoformat()
        url = f"/timetable/sessions/{session.pk}/action/"
        for bad in ("", "x", "2027-99-99T10:00:00+05:30"):
            self.client.post(url, {"action": "accept", "start": bad})
        self.assertEqual(StudySession.objects.count(), 1)
        self.assertContains(page, start)
        response = self.client.post(url, {"action": "accept", "start": start}, follow=True)
        self.assertContains(response, "The session has a new time.")
        self.assertNotContains(response, "Yes, move it")

    def test_other_choices_in_the_missed_list(self):
        first, second = self.marked(), self.marked(self.second, days=2)
        data = {"date": self.start.isoformat(), "start_time": "19:00", "minutes": 20}
        edit = f"/timetable/sessions/{first.pk}/edit/"
        self.assertEqual(self.client.get(edit).status_code, 200)
        self.client.post(edit, data)
        self.assertEqual(first.reschedule.new_session.minutes, 20)
        self.client.post(f"/timetable/sessions/{second.pk}/action/", {"action": "reject"})
        self.assertEqual(second.reschedule.status, "rejected")
        self.marked(days=3)
        response = self.client.post("/timetable/missed/accept-all/", follow=True)
        self.assertContains(response, "Sessions with a new time: 1")

    def test_pages_in_hindi(self):
        self.marked()
        set_language(self.user, "hi")
        self.assertContains(self.client.get("/timetable/"), "छूटे हुए सेशन")


class MissedIsolationTests(MissedTestMixin, APITestCase):
    def setUp(self):
        super().setUp()
        goal = self.make_planned_goal(self.other, title="Private plan")
        self.topic = self.add("Secret", goal=goal, user=self.other)
        self.private = self.marked(self.topic, user=self.other)

    def test_web(self):
        base = f"/timetable/sessions/{self.private.pk}/"
        self.assertEqual(self.client.get(f"{base}study/").status_code, 404)
        for path, action in (
            ("study/", "start"),
            ("study/", "finish"),
            ("action/", "accept"),
            ("action/", "reject"),
        ):
            data = {"action": action, "minutes": 10, "start": ""}
            response = self.client.post(base + path, data, format="multipart")
            self.assertEqual(response.status_code, 404)
        for goal in (self.topic.goal, self.goal):
            url = f"/timetable/study-now/{goal.pk}/{self.topic.pk}/"
            self.assertEqual(self.client.post(url).status_code, 404)
        self.client.post("/timetable/missed/accept-all/")
        self.check_unchanged()

    def test_api(self):
        base = "/api/v1/timetable/"
        time = {"date": self.start.isoformat(), "start_time": "10:00", "minutes": 15}
        for path, data in (
            (f"sessions/{self.private.pk}/start/", {}),
            (f"missed/{self.private.pk}/accept/", {"start": "2030-01-01T10:00:00Z"}),
            (f"missed/{self.private.pk}/reschedule/", time),
            (f"missed/{self.private.pk}/reject/", {}),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(base + path, data).status_code, 404)
        response = self.client.post(f"{base}study-now/", {"topic": self.topic.pk})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get(f"{base}missed/").data, [])
        self.check_unchanged()

    def check_unchanged(self):
        self.private.refresh_from_db()
        self.assertEqual(self.private.status, "missed")
        self.assertFalse(RescheduleHistory.objects.exists())
        self.assertEqual(StudySession.objects.count(), 1)


class MissedApiTests(MissedTestMixin, APITestCase):
    url = "/api/v1/timetable/"

    def test_missed_flow(self):
        first, second = self.miss(), self.miss(self.second, days=2)
        items = self.client.get(f"{self.url}missed/").data
        self.assertEqual({item["session"]["id"] for item in items}, {first.pk, second.pk})
        start = next(item["start"] for item in items if item["session"]["id"] == first.pk)
        response = self.client.post(f"{self.url}missed/{first.pk}/accept/", {"start": start})
        self.assertEqual(response.status_code, 200)
        data = {"date": self.start.isoformat(), "start_time": "10:00", "minutes": 15}
        url = f"{self.url}missed/{second.pk}/"
        self.assertEqual(self.client.post(f"{url}reschedule/", data).status_code, 200)
        self.assertEqual(self.client.post(f"{url}reject/").status_code, 409)
        self.assertEqual(self.client.post(f"{self.url}missed/accept-all/").data["moved"], 0)

    def test_timer_flow(self):
        response = self.client.post(f"{self.url}study-now/", {"topic": self.first.pk})
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["is_extra"])
        url = f"{self.url}sessions/{response.data['id']}/"
        self.assertEqual(self.client.post(f"{url}start/").status_code, 200)
        response = self.client.post(f"{url}done/", {"done": True, "minutes": 50})
        self.assertEqual(response.data["studied_minutes"], 50)
        self.assertEqual(self.client.post(f"{url}start/").status_code, 409)
        response = self.client.post(f"{url}done/", {"done": True, "minutes": 0})
        self.assertEqual(response.status_code, 400)
