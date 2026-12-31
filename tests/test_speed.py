import datetime

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from learning_studio import notes
from learning_studio.tests.test_practice import PracticeTestMixin
from notifications.models import Notification
from planner.tests.test_timetable import PlannerTestMixin


class QueryTestMixin:
    """More data must not mean more queries."""

    def queries(self, url):
        self.client.get(url)
        with CaptureQueriesContext(connection) as context:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return len(context)

    def assert_constant(self, urls, add_data):
        before = {url: self.queries(url) for url in urls}
        add_data()
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.queries(url), before[url])


class ListTests(QueryTestMixin, PracticeTestMixin, TestCase):
    def add_data(self, number):
        for index in range(number):
            goal = self.make_goal(title=f"Goal {number}-{index}")
            title = f"Topic {number}-{index}"
            topic = self.add(title, goal=goal)
            notes.create_note(self.user, title=title, topic=topic)
            Notification.objects.create(
                user=self.user,
                kind="daily",
                data={"sessions": 1},
                path="/",
                event_key=title,
            )
            self.add(title)
            self.play(1)

    def test_learner_pages(self):
        self.add_data(2)
        urls = [
            reverse("dashboard:home"),
            reverse("dashboard:progress"),
            reverse("goals:list"),
            reverse("goals:detail", args=[self.goal.pk]),
            reverse("learning_studio:notes"),
            reverse("notifications:list"),
            reverse("learning_studio:quiz", args=[self.goal.pk, self.topic.pk]),
            reverse("progress_api:overview"),
        ]
        self.assert_constant(urls, lambda: self.add_data(6))

    def test_content_pages_do_not_ask_for_every_item(self):
        self.client.force_login(
            User.objects.create_superuser(
                email="admin@example.com", password="correct-Horse-battery-9"
            )
        )
        topic = self.topic.catalog_topic_id
        self.assertLess(self.queries(reverse("dashboard:content")), 15)
        self.assertLess(self.queries(reverse("dashboard:content_topic", args=[topic])), 30)
        self.assertLess(self.queries(reverse("dashboard:management")), 35)


class TimetableTests(QueryTestMixin, PlannerTestMixin, TestCase):
    def test_more_sessions(self):
        # Enough for the whole goal, so the hint to plan again needs the same checks both times.
        self.add_sessions(range(8, 12))
        week = f"{reverse('planner:timetable')}?week={self.start}"
        urls = [week, reverse("planner:timetable"), reverse("dashboard:home")]
        self.assert_constant(urls, lambda: self.add_sessions(range(12, 20)))

    def add_sessions(self, hours):
        for hour in hours:
            for day in (0, 1):
                self.add_own(day=day, time=datetime.time(hour, 0))
