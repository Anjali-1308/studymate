from django.http import Http404
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from learning_studio import games, reports
from learning_studio.exceptions import NoExercises, TooManyReports
from learning_studio.models import (
    ContentReport,
    Flashcard,
    GameSetting,
    PracticeExercise,
    QuizQuestion,
    TopicContent,
)

from .test_games import GameTestMixin
from .test_lessons import StudioTestMixin
from .test_practice import PracticeTestMixin


def make_admin():
    return User.objects.create_superuser(
        email="admin@example.com", password="correct-Horse-battery-9"
    )


class ReportTestMixin(StudioTestMixin):
    def report(self, user=None, **changes):
        data = {"reason": "wrong", "message": "Line 2", **changes}
        return reports.report_content(user or self.user, "lesson", self.lesson.pk, **data)

    def page(self, kind="lesson", pk=None):
        return reverse("learning_studio:report", args=[kind, pk or self.lesson.pk])


class ReportTests(ReportTestMixin, TestCase):
    def test_a_second_report_replaces_the_open_one(self):
        self.report()
        self.report(reason="unclear")
        self.assertEqual(ContentReport.objects.get().reason, "unclear")
        self.report(user=self.other)
        reports.close_reports(ContentReport.objects.all(), "resolved")
        self.report()
        self.assertEqual(ContentReport.objects.count(), 3)
        self.assertEqual(ContentReport.objects.filter(closed_at=None).count(), 1)

    def test_only_published_content(self):
        TopicContent.objects.filter(pk=self.lesson.pk).update(is_published=False)
        with self.assertRaises(Http404):
            self.report()
        self.assertEqual(self.client.get(self.page()).status_code, 404)
        self.assertEqual(self.client.get(self.page("unknown")).status_code, 404)

    def test_limit_per_day(self):
        old, reports.MAX_PER_DAY = reports.MAX_PER_DAY, 1
        self.addCleanup(setattr, reports, "MAX_PER_DAY", old)
        self.report()
        reports.close_reports(ContentReport.objects.all(), "rejected")
        with self.assertRaises(TooManyReports):
            self.report()

    def test_page_goes_back_but_never_to_another_site(self):
        self.assertContains(self.client.get(self.url()), self.page())
        data = {"reason": "language", "next": self.url()}
        self.assertRedirects(self.client.post(self.page(), data), self.url())
        self.assertEqual(ContentReport.objects.get().user, self.user)
        for url in ("https://evil.example/", "//evil.example", "javascript:alert(1)"):
            with self.subTest(url=url):
                response = self.client.get(self.page(), {"next": url})
                self.assertEqual(response.context["next"], reverse("dashboard:home"))
                response = self.client.post(self.page(), {"reason": "other", "next": url})
                self.assertRedirects(response, reverse("dashboard:home"))

    def test_login_is_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.page()).status_code, 302)
        self.assertEqual(self.client.post(self.page(), {"reason": "wrong"}).status_code, 302)
        self.assertFalse(ContentReport.objects.exists())


class ReportEveryKindTests(PracticeTestMixin, GameTestMixin, TestCase):
    def test_links_lead_to_a_report(self):
        for kind, model in (
            ("lesson", TopicContent),
            ("question", QuizQuestion),
            ("card", Flashcard),
            ("exercise", PracticeExercise),
        ):
            with self.subTest(kind=kind):
                content = model.objects.first()
                url = reverse("learning_studio:report", args=[kind, content.pk])
                self.assertEqual(self.client.get(url).status_code, 200)
                self.client.post(url, {"reason": "wrong"})
                report = ContentReport.objects.get(kind=kind)
                self.assertEqual(reports.content_of(report), content)
        self.assertContains(self.client.get(self.page("flashcards")), "/learn/report/card/")
        page = self.page("exercise", "exercise-1")
        self.assertContains(self.client.get(page), "/learn/report/exercise/")


class ReportAdminTests(ReportTestMixin, TestCase):
    def test_review(self):
        report = self.report()
        self.client.force_login(make_admin())
        url = reverse("admin:learning_studio_contentreport_changelist")
        self.assertContains(self.client.get(url), "Open the content")
        change = reverse("admin:learning_studio_contentreport_change", args=[report.pk])
        self.assertContains(self.client.get(change), "Line 2")
        add = reverse("admin:learning_studio_contentreport_add")
        self.assertEqual(self.client.get(add).status_code, 403)

        for action in ("unpublish_content", "resolve"):
            self.client.post(url, {"action": action, "_selected_action": [report.pk]})
        report.refresh_from_db()
        self.lesson.refresh_from_db()
        self.assertEqual((report.status, self.lesson.is_published), ("resolved", False))
        self.assertIsNotNone(report.closed_at)

        self.lesson.delete()
        self.assertContains(self.client.get(url), "deleted")


class ReportApiTests(ReportTestMixin, APITestCase):
    def test_report(self):
        url = reverse("learning_api:reports")
        data = {"kind": "lesson", "object_id": self.lesson.pk, "reason": "wrong"}
        response = self.client.post(url, data, format="json")
        self.assertEqual((response.status_code, response.json()["status"]), (201, "open"))
        missing = {**data, "object_id": 999999}
        self.assertEqual(self.client.post(url, missing, format="json").status_code, 404)
        bad = {**data, "reason": "x"}
        self.assertEqual(self.client.post(url, bad, format="json").status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.post(url, data, format="json").status_code, 403)


class GameSettingTests(GameTestMixin, TestCase):
    def test_a_game_can_be_switched_off(self):
        GameSetting.objects.create(game="fill", is_enabled=False)
        self.assertNotIn("fill", games.games_for_topic(self.topic))
        self.assertIn("output", games.games_for_topic(self.topic))
        with self.assertRaises(NoExercises):
            games.start_round(self.user, self.topic, "fill")

    def test_size_and_time(self):
        GameSetting.objects.create(game="challenge", size=2, seconds=None)
        GameSetting.objects.create(game="fill", size=3, seconds=60)
        challenge = games.start_round(self.user, self.topic, "challenge")
        self.assertEqual((challenge.total, challenge.ends_at), (2, None))
        self.assertIsNotNone(games.start_round(self.user, self.topic, "fill").ends_at)
        self.assertContains(self.client.get(self.page("games")), "Time: 60 seconds")

    def test_admin(self):
        self.client.force_login(make_admin())
        url = reverse("admin:learning_studio_gamesetting_add")
        data = {"game": "match", "is_enabled": "on", "size": "50"}
        self.assertEqual(self.client.post(url, data).status_code, 200)
        self.client.post(url, {**data, "size": "4"})
        self.assertEqual(GameSetting.objects.get().size, 4)


class LessonDescriptionTests(StudioTestMixin, TestCase):
    def test_description_is_on_the_topic_page(self):
        TopicContent.objects.filter(pk=self.lesson.pk).update(description="Your very first step")
        self.assertContains(self.client.get(self.url("topic")), "Your very first step")
