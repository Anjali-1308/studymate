import datetime

from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from dashboard import management
from learning_studio import games, notes, reports, services
from learning_studio.library import read_library
from learning_studio.library.exercises import read_exercises
from learning_studio.library.practice import read_practice
from learning_studio.models import ContentSection, Flashcard, PracticeExercise, TopicContent
from learning_studio.tests.test_games import GameTestMixin
from learning_studio.tests.test_practice import PracticeTestMixin
from progress.models import StudyActivityLog
from progress.services import record_activity
from syllabus.models import CatalogTopic
from syllabus.tests.library import load_small_library


def make_staff(**extra):
    return User.objects.create_user(
        email="staff@example.com",
        password="correct-Horse-battery-9",
        email_verified_at=timezone.now(),
        is_staff=True,
        **extra,
    )


class OverviewTests(PracticeTestMixin, GameTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        PracticeTestMixin.play(self, 6)
        exercise = self.exercise("fill")
        games.practise(self.user, self.topic, exercise, text="x")
        reports.report_content(self.user, "lesson", self.lesson.pk, reason="wrong")
        notes.create_note(self.user, title="My secret note")
        self.staff = make_staff()

    def answer(self, *args, **options):
        return PracticeTestMixin.answer(self, *args, **options)

    def test_numbers(self):
        old = timezone.localdate() - datetime.timedelta(days=20)
        entry = record_activity(self.other, kind="lesson", event_key="x")
        StudyActivityLog.objects.filter(pk=entry.pk).update(local_date=old)
        record_activity(self.staff, kind="lesson", event_key="x")
        data = management.overview()
        self.assertEqual(
            data["users"],
            {
                "total": 2,
                "verified": 2,
                "new_this_week": 2,
                "active_7_days": 1,
                "active_30_days": 2,
            },
        )
        self.assertEqual(data["goals"], {"total": 1, "active": 1, "completed": 0})
        self.assertEqual(data["topics"], {"total": 10, "completed": 0})
        self.assertEqual(data["activity"], {"quizzes": 1, "games": 0, "practice": 1})
        self.assertEqual(data["content"]["lessons"], {"total": 20, "published": 20, "draft": 20})
        self.assertEqual(data["content"]["exercises"]["total"], 132)
        self.assertEqual(data["open_reports"], 1)
        self.assertEqual(len(management.active_learners_by_day()), 14)

    def test_page_shows_no_private_data(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("dashboard:management"))
        self.assertContains(response, "Active learners in the last 14 days")
        self.assertContains(response, "Your first Python program")
        self.assertNotContains(response, "My secret note")
        self.assertNotContains(response, self.user.email)

    def test_only_for_administrators(self):
        topic = self.topic.catalog_topic_id
        urls = [
            reverse("dashboard:management"),
            reverse("dashboard:content"),
            reverse("dashboard:content_topic", args=[topic]),
        ]
        publish = reverse("dashboard:content_publish", args=[topic])
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertEqual(self.client.post(publish).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard:home")), urls[0])
        self.client.logout()
        for url in urls:
            self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")


class PublishTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_small_library()
        services.load_lessons(read_library())
        services.load_practice(read_practice())
        services.load_exercises(read_exercises())
        cls.topic = CatalogTopic.objects.get(slug="loops", subject__slug="python")

    def setUp(self):
        self.admin = User.objects.create_superuser(
            email="admin@example.com", password="correct-Horse-battery-9"
        )
        self.client.force_login(self.admin)
        self.page = reverse("dashboard:content_topic", args=[self.topic.pk])
        self.publish = reverse("dashboard:content_publish", args=[self.topic.pk])

    def published(self):
        return sum(
            model.objects.filter(is_published=True).count() for model in management.CONTENT.values()
        )

    def send(self, **changes):
        version = management.content_version(self.topic.pk)
        data = {"action": "publish", "confirm": "on", "version": version, **changes}
        return self.client.post(self.publish, data, follow=True)

    def test_list(self):
        rows = management.topics_with_content()
        self.assertEqual(len(rows), 14)
        row = next(row for row in rows if row["topic"] == self.topic)
        # 1 lesson, 6 questions, 4 cards and 5 exercises, in two languages.
        self.assertEqual((row["total"], row["published"]), (32, 0))
        self.assertContains(self.client.get(reverse("dashboard:content")), "0/32")

    def test_page_shows_everything_in_both_languages(self):
        response = self.client.get(self.page)
        for text in (
            "Repeating with loops",
            "लूप से दोहराना",
            "Which word ends a loop at once?",
            "Press Ctrl and C.",
            "Match each word with its job.",
        ):
            self.assertContains(response, text)

    def test_publish_and_unpublish_one_topic(self):
        self.assertContains(self.send(), "Published: 32")
        self.assertEqual(self.published(), 32)
        lesson = TopicContent.objects.filter(topic=self.topic).first()
        self.assertEqual((lesson.is_published, lesson.review_status), (True, "reviewed"))
        self.assertContains(self.send(action="unpublish"), "Unpublished: 32")
        self.assertEqual(self.published(), 0)

    def test_reading_must_be_confirmed(self):
        self.assertContains(self.send(confirm=""), "Read everything first")
        self.assertEqual(self.published(), 0)

    def test_changed_content_must_be_read_again(self):
        version = management.content_version(self.topic.pk)
        card = Flashcard.objects.filter(topic=self.topic).first()
        card.back = "Changed"
        card.save()
        self.assertContains(self.send(version=version), "changed in the meantime")
        self.assertEqual(self.published(), 0)
        self.assertContains(self.send(), "Published: 32")

    def test_publishing_needs_the_permission(self):
        staff = make_staff()
        self.client.force_login(staff)
        self.assertNotContains(self.client.get(self.page), "Publish this topic")
        self.assertEqual(self.client.post(self.publish).status_code, 403)
        for name in management.PERMISSIONS:
            staff.user_permissions.add(Permission.objects.get(codename=name.split(".")[1]))
        self.assertContains(self.client.get(self.page), "Publish this topic")
        self.assertContains(self.send(), "Published: 32")

    def test_text_is_escaped(self):
        section = ContentSection.objects.filter(content__topic=self.topic).first()
        section.body = "<script>x</script>"
        section.save()
        PracticeExercise.objects.filter(topic=self.topic).update(hint="<b>x</b>")
        response = self.client.get(self.page)
        self.assertNotContains(response, "<script>x</script>")
        self.assertNotContains(response, "<b>x</b>")

    def test_unknown_topic(self):
        url = reverse("dashboard:content_topic", args=[999999])
        self.assertEqual(self.client.get(url).status_code, 404)


class ManagementApiTests(APITestCase):
    def test_only_for_administrators(self):
        url = reverse("management_api:overview")
        self.assertEqual(self.client.get(url).status_code, 403)
        learner = User.objects.create_user(
            email="asha@example.com", password="x", email_verified_at=timezone.now()
        )
        self.client.force_login(learner)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(make_staff())
        data = self.client.get(url).json()
        self.assertEqual((data["users"]["total"], len(data["active_by_day"])), (1, 14))
