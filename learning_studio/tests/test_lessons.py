import subprocess
import sys
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.http import Http404
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import translation
from rest_framework.test import APITestCase

from accounts.models import User
from accounts.profile_services import set_language
from goals import topic_services
from goals.tests.test_topics import SyllabusTestMixin
from learning_studio import selectors, services
from learning_studio.exceptions import AnswersMissing
from learning_studio.library import read_library
from learning_studio.models import ContentSection, LearningActivity, TopicContent
from learning_studio.templatetags.lesson_text import lesson_text
from progress.models import StudyActivityLog


class StudioTestMixin(SyllabusTestMixin):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        services.load_lessons(read_library(), publish=True)

    def setUp(self):
        super().setUp()
        topic_services.apply_template(self.user, self.goal.pk, self.python)
        self.topic = self.goal.topics.first()
        self.lesson = selectors.lesson_for_topic(self.topic, "lesson-1")

    def checks(self, lesson=None):
        return (lesson or self.lesson).sections.filter(kind="check")

    def answers(self, *, right=True, lesson=None):
        return {
            check.pk: check.answer if right else (check.answer + 1) % len(check.options)
            for check in self.checks(lesson)
        }

    def submit(self, **options):
        return services.submit_lesson(self.user, self.topic, self.lesson, self.answers(**options))

    def url(self, name="lesson", topic=None):
        topic = topic or self.topic
        args = [topic.goal_id, topic.pk] + (["lesson-1"] if name == "lesson" else [])
        return reverse(f"learning_studio:{name}", args=args)

    def post_data(self, **options):
        return {f"check-{pk}": answer for pk, answer in self.answers(**options).items()}


class LibraryTests(SimpleTestCase):
    def test_every_example_gives_the_output_shown(self):
        for lesson in read_library():
            for section in lesson["sections"]:
                if section["kind"] != "example":
                    continue
                with self.subTest(topic=lesson["topic"], title=section["title"]["en"]):
                    done = subprocess.run(
                        [sys.executable, "-I", "-c", section["code"]],
                        capture_output=True,
                        text=True,
                        timeout=20,
                        check=True,
                    )
                    self.assertEqual(done.stdout.strip(), section["output"])

    def test_every_lesson_is_complete_in_both_languages(self):
        for lesson in read_library():
            checks = [item for item in lesson["sections"] if item["kind"] == "check"]
            self.assertGreaterEqual(len(checks), 2, lesson["topic"])
            for check in checks:
                self.assertLess(check["answer"], len(check["options"]))
                self.assertTrue(check["why"]["en"] and check["why"]["hi"])
            for section in lesson["sections"]:
                self.assertEqual(bool(section["body"]["en"]), bool(section["body"]["hi"]))


class LessonTextTests(SimpleTestCase):
    def test_formats(self):
        self.assertEqual(
            lesson_text("Use **bold** and `a**b**c`.\n- one\n- two\nEnd"),
            "<p>Use <strong>bold</strong> and <code>a**b**c</code>.</p>"
            "<ul><li>one</li><li>two</li></ul><p>End</p>",
        )

    def test_html_is_escaped(self):
        html = lesson_text("<script>alert(1)</script> `<b>` **<i>**\n- <img src=x>")
        for tag in ("<script", "<b>", "<i>", "<img"):
            self.assertNotIn(tag, html)


class LoadTests(SyllabusTestMixin, TestCase):
    def test_new_lessons_are_unpublished_drafts(self):
        out = StringIO()
        call_command("load_starter_lessons", stdout=out)
        self.assertIn("20 lessons added", out.getvalue())
        lessons = TopicContent.objects.all()
        self.assertEqual(lessons.filter(is_published=False, review_status="draft").count(), 20)
        self.assertTrue(all("AI" in lesson.source for lesson in lessons))

    def test_loading_again_keeps_changes(self):
        services.load_lessons(read_library())
        TopicContent.objects.filter(language="en").update(title="My title")
        self.assertEqual(services.load_lessons(read_library(), publish=True), (0, []))
        self.assertEqual(TopicContent.objects.filter(title="My title").count(), 10)
        self.assertFalse(TopicContent.objects.filter(is_published=True).exists())

    def test_unknown_topic_is_reported(self):
        lesson = {**read_library()[0], "topic": "python.unknown"}
        self.assertEqual(services.load_lessons([lesson]), (0, ["python.unknown"]))


class SelectorTests(StudioTestMixin, TestCase):
    def test_language_with_english_as_fallback(self):
        with translation.override("hi"):
            self.assertEqual(selectors.lessons_for_topic(self.topic)[0].language, "hi")
            TopicContent.objects.filter(language="hi").update(is_published=False)
            self.assertEqual(selectors.lessons_for_topic(self.topic)[0].language, "en")

    def test_unpublished_lessons_are_hidden(self):
        TopicContent.objects.update(is_published=False)
        self.assertEqual(selectors.lessons_for_topic(self.topic), [])
        with self.assertRaises(Http404):
            selectors.lesson_for_topic(self.topic, "lesson-1")

    def test_own_topics_have_no_lessons(self):
        self.assertEqual(selectors.lessons_for_topic(self.add("My own topic")), [])


class SubmitTests(StudioTestMixin, TestCase):
    def test_wrong_answers_do_not_complete(self):
        results, passed = self.submit(right=False)
        self.assertFalse(passed)
        self.assertFalse(any(result.is_right for result in results))
        self.assertIsNone(LearningActivity.objects.get().completed_at)
        self.assertFalse(StudyActivityLog.objects.exists())

    def test_right_answers_complete_once(self):
        self.submit(right=False)
        self.assertTrue(self.submit()[1])
        first = LearningActivity.objects.get().completed_at
        self.submit()
        self.submit(right=False)
        activity = LearningActivity.objects.get()
        self.assertEqual((activity.completed_at, activity.attempts), (first, 4))
        entry = StudyActivityLog.objects.get()
        self.assertEqual((entry.user, entry.kind, entry.topic), (self.user, "lesson", self.topic))

    def test_answers_must_be_complete_and_possible(self):
        good = self.answers()
        first = next(iter(good))
        for answers in ({}, {first: good[first]}, {**good, first: 99}):
            with self.subTest(answers=answers), self.assertRaises(AnswersMissing):
                services.submit_lesson(self.user, self.topic, self.lesson, answers)
        self.assertFalse(LearningActivity.objects.exists())

    def test_topic_starts_but_is_never_finished_automatically(self):
        self.submit()
        self.topic.refresh_from_db()
        self.assertEqual(self.topic.status, "in_progress")

    def test_completion_counts_in_every_language(self):
        self.submit()
        with translation.override("hi"):
            status = selectors.lesson_statuses(self.user, self.topic)[0]
        self.assertEqual((status.lesson.language, status.is_completed), ("hi", True))

    def test_check_needs_a_possible_answer(self):
        for changes in ({"answer": None}, {"answer": 2}, {"answer": 0, "options": ["one"]}):
            data = {"kind": "check", "options": ["a", "b"], **changes}
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                ContentSection(content=self.lesson, **data).clean()


class PageTests(StudioTestMixin, TestCase):
    def test_opening_a_lesson_does_not_complete_it(self):
        response = self.client.get(self.url())
        self.assertContains(response, "Your first Python program")
        self.assertNotContains(response, "Text must be inside quotation marks")
        self.assertFalse(LearningActivity.objects.exists())

    def test_answering_shows_hints_and_then_completes(self):
        response = self.client.post(self.url(), self.post_data(right=False))
        self.assertContains(response, "Text must be inside quotation marks")
        response = self.client.post(self.url(), self.post_data())
        self.assertContains(response, "This lesson is complete")
        response = self.client.get(self.url("topic"))
        self.assertContains(response, "You have finished all lessons")

    def test_missing_answers_show_a_message(self):
        response = self.client.post(self.url(), {})
        self.assertContains(response, "Answer every question first.")

    def test_topic_without_lessons(self):
        response = self.client.get(self.url("topic", self.add("My own topic")))
        self.assertContains(response, "There is no lesson for this topic yet")

    def test_hindi_page(self):
        set_language(self.user, "hi")
        self.assertContains(self.client.get(self.url()), "आपका पहला पाइथन प्रोग्राम")

    def test_goal_page_links_to_the_topic(self):
        response = self.client.get(reverse("goals:detail", args=[self.goal.pk]))
        self.assertContains(response, self.url("topic"))

    def test_other_users_get_404(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url("topic")).status_code, 404)
        self.assertEqual(self.client.get(self.url()).status_code, 404)
        self.assertEqual(self.client.post(self.url(), self.post_data()).status_code, 404)
        self.assertFalse(LearningActivity.objects.exists())

    def test_progress_of_another_user_is_not_shown(self):
        self.submit()
        goal = self.make_goal(self.other)
        topic_services.apply_template(self.other, goal.pk, self.python)
        topic = goal.topics.first()
        self.assertFalse(selectors.lesson_statuses(self.other, topic)[0].is_completed)

    def test_login_is_required(self):
        self.client.logout()
        for name in ("topic", "lesson"):
            self.assertRedirects(
                self.client.get(self.url(name)),
                f"{reverse('accounts:login')}?next={self.url(name)}",
            )


class AdminTests(StudioTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        TopicContent.objects.update(is_published=False)
        self.preview = reverse("learning_studio:preview", args=[self.lesson.pk])
        self.admin = User.objects.create_superuser(
            email="admin@example.com", password="correct-Horse-battery-9"
        )

    def test_only_administrators_see_the_preview(self):
        self.assertEqual(self.client.get(self.preview).status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.preview), "Preview for administrators")

    def test_only_reviewed_lessons_are_published(self):
        self.client.force_login(self.admin)
        url = reverse("admin:learning_studio_topiccontent_changelist")

        def run(action):
            self.client.post(url, {"action": action, "_selected_action": [self.lesson.pk]})
            self.lesson.refresh_from_db()
            return self.lesson.is_published

        self.assertFalse(run("publish"))
        run("mark_as_reviewed")
        self.assertTrue(run("publish"))
        self.assertFalse(run("unpublish"))

    def test_admin_pages_open(self):
        self.client.force_login(self.admin)
        for url in (
            reverse("admin:learning_studio_topiccontent_changelist"),
            reverse("admin:learning_studio_topiccontent_add"),
            reverse("admin:learning_studio_topiccontent_change", args=[self.lesson.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 200, url)


class LessonApiTests(StudioTestMixin, APITestCase):
    def setUp(self):
        super().setUp()
        args = [self.goal.pk, self.topic.pk]
        self.list_url = reverse("learning_api:lessons", args=args)
        self.lesson_url = reverse("learning_api:lesson", args=[*args, "lesson-1"])

    def post(self, answers):
        data = {"answers": {str(key): value for key, value in answers.items()}}
        return self.client.post(self.lesson_url, data, format="json")

    def test_answers_stay_secret_until_submitted(self):
        response = self.client.get(self.lesson_url)
        self.assertEqual(response.status_code, 200)
        for section in response.json()["sections"]:
            self.assertNotIn("answer", section)
            self.assertNotIn("explanation", section)

    def test_complete_a_lesson(self):
        self.assertFalse(self.post(self.answers(right=False)).json()["is_completed"])
        response = self.post(self.answers())
        self.assertTrue(response.json()["is_completed"])
        self.assertTrue(response.json()["results"][0]["explanation"])
        self.assertTrue(self.client.get(self.list_url).json()[0]["is_completed"])

    def test_bad_answers(self):
        response = self.post({})
        self.assertEqual((response.status_code, response.json()["code"]), (400, "answers_missing"))
        self.assertEqual(self.post({"x": 1}).status_code, 400)

    def test_other_users_and_guests(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.list_url).status_code, 404)
        self.assertEqual(self.client.get(self.lesson_url).status_code, 404)
        self.assertEqual(self.post(self.answers()).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(self.list_url).status_code, 403)
