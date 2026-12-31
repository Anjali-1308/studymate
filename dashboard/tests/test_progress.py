import json
import re

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.profile_services import set_language
from dashboard.progress import overview, weekly_activity
from goals import topic_services
from learning_studio.tests.test_practice import PracticeTestMixin
from progress.models import StudyActivityLog
from progress.services import local_date, record_activity


class ProgressTestMixin(PracticeTestMixin):
    def setUp(self):
        super().setUp()
        record_activity(self.user, kind="session", event_key="session:1", minutes=95)
        record_activity(self.other, kind="session", event_key="session:1", minutes=500)
        self.play(5)
        self.play(1)
        done = self.goal.topics.last()
        topic_services.set_status(self.user, self.goal.pk, done.pk, "completed")


class ProgressTests(ProgressTestMixin, TestCase):
    def test_numbers(self):
        data = overview(self.user)
        self.assertEqual(
            data["totals"],
            {
                "goals": 1,
                "goals_completed": 0,
                "topics": 10,
                "topics_completed": 1,
                "topics_pending": 9,
                "missed_sessions": 0,
                "study_minutes": 95,
                "points": 80,
            },
        )
        self.assertEqual([attempt.score for attempt in data["quizzes"]], [5, 1])
        self.assertEqual([attempt.score for attempt in data["weak_attempts"]], [1])
        self.assertEqual(data["streaks"].daily, 1)

    def test_week_has_seven_days(self):
        week = weekly_activity(self.user)
        self.assertEqual(len(week), 7)
        self.assertEqual(week[-1], {"date": local_date(self.user), "minutes": 95, "activities": 3})
        self.assertEqual(week[0]["minutes"], 0)

    def test_page(self):
        response = self.client.get(reverse("dashboard:progress"))
        self.assertContains(response, "1 h 35 min")
        self.assertContains(response, "First topic finished")
        self.assertContains(response, "integrity=")
        found = re.search(
            r'<script id="chart-data" type="application/json">(.*?)</script>',
            response.content.decode(),
        )
        charts = json.loads(found[1])
        self.assertEqual(charts["week"]["values"][-1], 95)
        self.assertEqual(len(charts["week"]["labels"]), 7)
        self.assertEqual(charts["quizzes"]["values"], [83, 17])
        self.assertContains(self.client.get(reverse("dashboard:home")), "Points: 80")

    def test_hindi_page(self):
        set_language(self.user, "hi")
        self.assertContains(self.client.get(reverse("dashboard:progress")), "मेरी प्रगति")

    def test_a_new_learner_sees_an_empty_page(self):
        StudyActivityLog.objects.filter(user=self.other).delete()
        self.client.force_login(self.other)
        response = self.client.get(reverse("dashboard:progress"))
        self.assertContains(response, "You have not finished a quiz yet.")
        self.assertContains(response, "0 h 0 min")

    def test_login_is_required(self):
        self.client.logout()
        url = reverse("dashboard:progress")
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")


class ProgressApiTests(ProgressTestMixin, APITestCase):
    def test_only_own_numbers(self):
        url = reverse("progress_api:overview")
        data = self.client.get(url).json()
        self.assertEqual((data["totals"]["points"], len(data["week"])), (80, 7))
        self.assertEqual(data["weak_topics"], [self.topic.pk])
        self.assertEqual(len(data["badges"]), 16)
        self.client.force_login(self.other)
        data = self.client.get(url).json()
        self.assertEqual((data["totals"]["points"], data["totals"]["study_minutes"]), (0, 500))
        self.assertEqual((data["quizzes"], data["goals"]), ([], []))
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 403)
