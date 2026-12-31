import datetime
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from accounts.profile_services import get_availability, get_profile, set_language, update_profile
from goals import services as goal_services
from goals import topic_services
from goals.models import LearningTopic
from goals.tests.test_goals import GoalTestMixin
from planner import services
from planner.exceptions import (
    NothingToPlan,
    SessionCompleted,
    SessionInPast,
    SessionOverlap,
    SessionPastMidnight,
    TopicNotActive,
)
from planner.models import StudyDay, StudySession
from planner.selectors import forecasts, local_today, needs_update, week_plan

INDIA = ZoneInfo("Asia/Kolkata")
SIX = datetime.time(18, 0)


class PlannerTestMixin(GoalTestMixin):
    """The goal starts in two days, so the time of the test run does not matter."""

    def setUp(self):
        super().setUp()
        self.start = local_today(self.user) + datetime.timedelta(days=2)
        self.goal = self.make_planned_goal()
        self.first = self.add("Variables", minutes=45)
        self.second = self.add("Loops", minutes=30, prerequisites=[self.first.pk])

    def make_planned_goal(self, user=None, **changes):
        dates = {
            "start_date": self.start,
            "target_date": self.start + datetime.timedelta(days=60),
        }
        return self.make_goal(user, **{**dates, **changes})

    def add(self, title, minutes=30, goal=None, user=None, **data):
        return topic_services.add_topic(
            user or self.user,
            (goal or self.goal).pk,
            {"title": title, "estimated_minutes": minutes, **data},
        )

    def study(self, topic=None):
        sessions = StudySession.objects.filter(user=self.user, kind="study")
        return list(sessions.filter(topic=topic) if topic else sessions)

    def forecast(self):
        return forecasts(self.user)[0]

    def add_own(self, topic=None, day=0, time=SIX, minutes=15):
        date = self.start + datetime.timedelta(days=day)
        return services.add_session(
            self.user, topic=topic or self.first, date=date, start_time=time, minutes=minutes
        )


class GenerateTests(PlannerTestMixin, TestCase):
    def test_timetable_follows_profile_and_topics(self):
        services.generate_timetable(self.user)
        self.assertEqual(sum(s.minutes for s in self.study(self.first)), 45)
        self.assertEqual(sum(s.minutes for s in self.study(self.second)), 30)
        first = self.study()[0]
        local = first.starts_at.astimezone(INDIA)
        self.assertEqual((local.date(), local.time()), (self.start, SIX))
        self.assertEqual(first.study_day.date, self.start)
        self.assertLess(self.study(self.first)[-1].ends_at, self.study(self.second)[0].starts_at)
        self.assertEqual(StudySession.objects.filter(kind="revision").count(), 4)
        self.assertTrue(all(s.minutes <= 15 for s in StudySession.objects.all()))

    def test_daily_limit_covers_all_goals(self):
        other = self.make_planned_goal(title="Learn Java", daily_minutes=60)
        self.add("Classes", minutes=300, goal=other)
        update_profile(self.user, data={"daily_minutes": 45})
        services.generate_timetable(self.user)
        for day in StudyDay.objects.filter(user=self.user):
            self.assertLessEqual(sum(day.sessions.values_list("minutes", flat=True)), 45)

    def test_only_study_days_are_used(self):
        days = {slot.weekday: (slot.weekday == 0, SIX) for slot in get_availability(self.user)}
        update_profile(self.user, data={}, study_days=days)
        services.generate_timetable(self.user)
        weekdays = {s.starts_at.astimezone(INDIA).weekday() for s in self.study()}
        self.assertEqual(weekdays, {0})

    def test_making_it_twice_creates_no_duplicates(self):
        count = services.generate_timetable(self.user)
        self.assertEqual(services.generate_timetable(self.user), count)
        self.assertEqual(StudySession.objects.count(), count)

    def test_completed_and_changed_sessions_stay(self):
        services.generate_timetable(self.user)
        done, moved = self.study(self.first)[:2]
        services.set_done(self.user, done.pk, True)
        evening = datetime.time(21, 0)
        services.move_session(self.user, moved.pk, date=self.start, start_time=evening, minutes=15)
        services.generate_timetable(self.user)
        done.refresh_from_db()
        moved.refresh_from_db()
        self.assertEqual(done.status, "completed")
        self.assertEqual(moved.starts_at.astimezone(INDIA).time(), evening)
        self.assertEqual(sum(s.minutes for s in self.study(self.first)), 45)
        self.assertGreater(self.study(self.second)[0].starts_at, moved.ends_at)

    def test_paused_goals_and_completed_topics_are_left_out(self):
        services.generate_timetable(self.user)
        topic_services.set_status(self.user, self.goal.pk, self.first.pk, "completed")
        self.assertTrue(needs_update(self.user, forecasts(self.user)))
        services.generate_timetable(self.user)
        self.assertEqual(self.study(self.first), [])
        self.assertTrue(self.study(self.second))
        self.assertFalse(needs_update(self.user, forecasts(self.user)))
        goal_services.change_status(self.user, self.goal.pk, "pause")
        with self.assertRaises(NothingToPlan):
            services.generate_timetable(self.user)

    def test_other_users_are_not_touched(self):
        goal = self.make_planned_goal(self.other)
        self.add("Private", goal=goal, user=self.other)
        services.generate_timetable(self.other)
        before = list(StudySession.objects.filter(user=self.other).values_list("pk", flat=True))
        services.generate_timetable(self.user)
        after = list(StudySession.objects.filter(user=self.other).values_list("pk", flat=True))
        self.assertEqual(before, after)

    def test_goal_without_topics(self):
        self.assertEqual(forecasts(self.other), [])
        self.make_planned_goal(self.other)
        self.assertEqual(forecasts(self.other)[0].state, "no_topics")
        with self.assertRaises(NothingToPlan):
            services.generate_timetable(self.other)


class ForecastTests(PlannerTestMixin, TestCase):
    def test_on_time(self):
        self.assertEqual(self.forecast().state, "not_planned")
        services.generate_timetable(self.user)
        forecast = self.forecast()
        self.assertEqual(
            (forecast.state, forecast.remaining, forecast.planned), ("on_time", 75, 75)
        )
        last = self.study()[-1].starts_at.astimezone(INDIA).date()
        self.assertEqual(forecast.finish_date, last)

    def test_unrealistic_target_gives_a_warning_with_the_time_needed(self):
        target = self.start + datetime.timedelta(days=1)
        goal_services.update_goal(self.user, self.goal.pk, {"target_date": target})
        services.generate_timetable(self.user)
        forecast = self.forecast()
        self.assertEqual(forecast.state, "late")
        self.assertEqual(forecast.needed_per_day, 40)
        self.assertContains(self.client.get("/timetable/"), "You need about 40 minutes")

    def test_all_done(self):
        for topic in (self.first, self.second):
            topic_services.set_status(self.user, self.goal.pk, topic.pk, "completed")
        self.assertEqual(self.forecast().state, "done")

    def test_new_topic_and_new_limit_ask_for_an_update(self):
        services.generate_timetable(self.user)
        self.assertFalse(needs_update(self.user, forecasts(self.user)))
        self.add("Functions")
        self.assertTrue(needs_update(self.user, forecasts(self.user)))
        services.generate_timetable(self.user)
        update_profile(self.user, data={"daily_minutes": 90})
        self.assertTrue(needs_update(self.user, forecasts(self.user)))
        services.generate_timetable(self.user)
        self.assertFalse(needs_update(self.user, forecasts(self.user)))


class SessionServiceTests(PlannerTestMixin, TestCase):
    def test_own_session_and_warnings(self):
        session, warnings = self.add_own()
        self.assertTrue(session.is_locked)
        self.assertEqual(warnings, [])
        _, warnings = self.add_own(time=datetime.time(20, 0), minutes=60)
        self.assertEqual(warnings, [services.OVER_LIMIT])
        _, warnings = self.add_own(topic=self.second, day=-1)
        self.assertEqual(warnings, [services.BEFORE_PREREQUISITE])

    def test_refused_times(self):
        self.add_own()
        cases = [
            ({"time": datetime.time(18, 10)}, SessionOverlap),
            ({"time": datetime.time(17, 50)}, SessionOverlap),
            ({"time": datetime.time(23, 50)}, SessionPastMidnight),
            ({"day": -5}, SessionInPast),
        ]
        for options, error in cases:
            with self.subTest(options=options), self.assertRaises(error):
                self.add_own(**options)
        self.add_own(time=datetime.time(18, 15))
        self.add_own(time=datetime.time(23, 45))

    def test_completed_sessions_cannot_change(self):
        session, _ = self.add_own()
        services.set_done(self.user, session.pk, True)
        self.first.refresh_from_db()
        self.assertEqual(self.first.status, LearningTopic.Status.IN_PROGRESS)
        with self.assertRaises(SessionCompleted):
            services.delete_session(self.user, session.pk)
        with self.assertRaises(SessionCompleted):
            services.move_session(
                self.user, session.pk, date=self.start, start_time=SIX, minutes=10
            )
        session = services.set_done(self.user, session.pk, False)
        self.assertIsNone(session.completed_at)
        services.delete_session(self.user, session.pk)

    def test_topic_must_be_the_users_own_and_active(self):
        goal = self.make_planned_goal(self.other)
        with self.assertRaises(TopicNotActive):
            self.add_own(topic=self.add("Private", goal=goal, user=self.other))
        goal_services.change_status(self.user, self.goal.pk, "pause")
        with self.assertRaises(TopicNotActive):
            self.add_own(topic=LearningTopic.objects.get(pk=self.first.pk))

    def test_database_refuses_two_sessions_at_the_same_time(self):
        session, _ = self.add_own()
        session.pk = None
        with self.assertRaises(IntegrityError), transaction.atomic():
            session.save(force_insert=True)

    def test_week_uses_the_users_timezone(self):
        update_profile(self.user, data={"timezone": "America/New_York"})
        self.user = User.objects.get(pk=self.user.pk)
        self.add_own(time=datetime.time(23, 0), day=1)
        date = self.start + datetime.timedelta(days=1)
        days = {day.date: len(day.sessions) for day in week_plan(self.user, date)}
        self.assertEqual(days[date], 1)
        self.assertEqual(sum(days.values()), 1)


class TimetablePageTests(PlannerTestMixin, TestCase):
    def week(self, date=None):
        return self.client.get(f"/timetable/?week={(date or self.start).isoformat()}")

    def test_make_and_show_the_timetable(self):
        self.assertContains(self.client.get("/timetable/"), "Not in the timetable yet.")
        response = self.client.post("/timetable/generate/", follow=True)
        self.assertContains(response, "Your timetable is ready.")
        page = self.week()
        self.assertContains(page, "6:00 PM")
        self.assertContains(page, "Variables")

    def test_nothing_to_plan(self):
        self.client.force_login(self.other)
        response = self.client.post("/timetable/generate/", follow=True)
        self.assertContains(response, "There is nothing to plan yet.")

    def test_odd_week_values(self):
        for value in ("", "x", "0001-01-01", "9999-12-31", "2027-02-30"):
            response = self.client.get("/timetable/", {"week": value})
            self.assertEqual(response.status_code, 200)

    def test_add_change_and_delete(self):
        data = {
            "topic": self.first.pk,
            "date": self.start.isoformat(),
            "start_time": "18:00",
            "minutes": 15,
        }
        self.assertContains(self.client.get("/timetable/sessions/new/"), "Learn Python: Variables")
        self.client.post("/timetable/sessions/new/", data)
        session = StudySession.objects.get()
        response = self.client.post("/timetable/sessions/new/", data)
        self.assertContains(response, "You already have a session at this time.")

        url = f"/timetable/sessions/{session.pk}/"
        self.assertContains(self.client.get(f"{url}edit/"), 'value="18:00"')
        response = self.client.post(f"{url}edit/", {**data, "minutes": 90}, follow=True)
        self.assertContains(response, "more study time than your daily limit")
        self.client.post(f"{url}action/", {"action": "delete"})
        self.assertFalse(StudySession.objects.exists())

    def test_done_from_the_dashboard(self):
        session, _ = self.add_own()
        now = timezone.now()
        StudySession.objects.filter(pk=session.pk).update(
            starts_at=now, ends_at=now + datetime.timedelta(minutes=15)
        )
        self.assertContains(self.client.get("/dashboard/"), "Variables")
        url = f"/timetable/sessions/{session.pk}/action/"
        response = self.client.post(url, {"action": "done", "from": "dashboard"})
        self.assertRedirects(response, "/dashboard/")
        session.refresh_from_db()
        self.assertTrue(session.is_completed)
        self.client.post(url, {"action": "undo"})
        session.refresh_from_db()
        self.assertFalse(session.is_completed)

    def test_pages_in_hindi(self):
        services.generate_timetable(self.user)
        set_language(self.user, "hi")
        self.assertContains(self.week(), "आपकी समय-सारणी")


class TimetableIsolationTests(PlannerTestMixin, APITestCase):
    def setUp(self):
        super().setUp()
        goal = self.make_planned_goal(self.other, title="Private plan")
        self.private_topic = self.add("Secret", goal=goal, user=self.other)
        services.generate_timetable(self.other)
        self.private = StudySession.objects.filter(user=self.other).first()

    def assert_unchanged(self):
        before = self.private.starts_at
        self.private.refresh_from_db()
        self.assertEqual((self.private.starts_at, self.private.status), (before, "planned"))

    def test_web(self):
        base = f"/timetable/sessions/{self.private.pk}/"
        self.assertEqual(self.client.get(f"{base}edit/").status_code, 404)
        data = {"date": self.start.isoformat(), "start_time": "10:00", "minutes": 15}
        response = self.client.post(f"{base}edit/", data, format="multipart")
        self.assertEqual(response.status_code, 404)
        for action in ("done", "delete", "explode"):
            response = self.client.post(f"{base}action/", {"action": action}, format="multipart")
            self.assertEqual(response.status_code, 404)
        self.assert_unchanged()
        page = self.client.get(f"/timetable/?week={self.start.isoformat()}")
        self.assertNotContains(page, "Secret")
        self.assertNotContains(self.client.get("/timetable/sessions/new/"), "Secret")
        data["topic"] = self.private_topic.pk
        self.client.post("/timetable/sessions/new/", data, format="multipart")
        self.assertFalse(StudySession.objects.filter(user=self.user).exists())

    def test_api(self):
        url = f"/api/v1/timetable/sessions/{self.private.pk}/"
        data = {"date": self.start.isoformat(), "start_time": "10:00", "minutes": 15}
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.put(url, data).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(self.client.post(f"{url}done/", {"done": True}).status_code, 404)
        self.assert_unchanged()
        response = self.client.get("/api/v1/timetable/", {"days": 62})
        self.assertEqual(response.data["sessions"], [])
        response = self.client.post(
            "/api/v1/timetable/sessions/", {**data, "topic": self.private_topic.pk}
        )
        self.assertEqual(response.data["code"], "topic_not_active")

    def test_login_is_needed(self):
        self.client.logout()
        for path in ("", "sessions/new/", f"sessions/{self.private.pk}/edit/"):
            self.assertIn("/accounts/login/", self.client.get(f"/timetable/{path}")["Location"])
        self.assertEqual(self.client.get("/api/v1/timetable/").status_code, 403)
        self.assertEqual(self.client.post("/api/v1/timetable/generate/").status_code, 403)


class TimetableApiTests(PlannerTestMixin, APITestCase):
    url = "/api/v1/timetable/"

    def test_generate_read_change_and_complete(self):
        count = self.client.post(f"{self.url}generate/").data["sessions"]
        self.assertEqual(count, StudySession.objects.count())
        response = self.client.get(self.url, {"first": self.start.isoformat(), "days": 1})
        self.assertEqual(sum(s["minutes"] for s in response.data["sessions"]), 30)
        self.assertEqual(response.data["forecasts"][0]["state"], "on_time")
        self.assertFalse(response.data["needs_update"])

        session = f"{self.url}sessions/{response.data['sessions'][0]['id']}/"
        data = {"date": self.start.isoformat(), "start_time": "10:00", "minutes": 120}
        response = self.client.put(session, data)
        self.assertEqual(len(response.data["warnings"]), 1)
        self.assertTrue(response.data["is_locked"])
        response = self.client.post(f"{session}done/", {"done": True})
        self.assertEqual(response.data["status"], "completed")
        self.assertEqual(self.client.put(session, data).status_code, 409)
        self.assertEqual(self.client.delete(session).status_code, 409)

    def test_add_and_validate(self):
        data = {
            "topic": self.first.pk,
            "date": self.start.isoformat(),
            "start_time": "18:00",
            "minutes": 15,
        }
        url = f"{self.url}sessions/"
        self.assertEqual(self.client.post(url, data).status_code, 201)
        self.assertEqual(self.client.post(url, data).status_code, 409)
        self.assertEqual(self.client.post(url, {**data, "minutes": 1}).status_code, 400)
        past = {**data, "date": "2020-01-01"}
        self.assertEqual(self.client.post(url, past).data["code"], "session_in_past")
        self.assertEqual(self.client.get(self.url, {"days": 500}).status_code, 400)
        response = self.client.get(self.url, {"first": "9999-12-31", "days": 7})
        self.assertEqual(response.data["sessions"], [])

    def test_empty_timetable(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(f"{self.url}generate/").status_code, 409)
        self.assertEqual(get_profile(self.other).daily_minutes, 60)
