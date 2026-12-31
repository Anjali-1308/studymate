from unittest import mock

from django.contrib import admin
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from accounts.profile_services import get_profile, set_language
from goals.models import LearningGoal, LearningTopic
from planner.models import StudySession
from syllabus.tests.library import load_small_library
from tutor import services
from tutor.content import clean_course
from tutor.exceptions import CannotTeach, DailyLimit
from tutor.models import AiRequest, Course, Question, TopicNote

from .base import COURSE, NOTE, make_user, save_note


def fake_ai(prompt, clean):
    return clean(COURSE if clean is clean_course else NOTE), "test"


@override_settings(GEMINI_API_KEY="x")
class FlowTestCase(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)
        patcher = mock.patch("tutor.ai.ask", side_effect=fake_ai)
        self.ai = patcher.start()
        self.addCleanup(patcher.stop)

    def start(self, text="photography"):
        response = self.client.post(reverse("tutor:start"), {"q": text}, follow=True)
        return response, LearningGoal.objects.filter(user=self.user).last()

    def notes_url(self, topic):
        return reverse("tutor:notes", args=[topic.goal_id, topic.pk])


class CourseTests(FlowTestCase):
    def test_one_name_makes_topics_dates_timetable_and_reminder(self):
        response, goal = self.start("  Photography ")
        self.assertRedirects(response, reverse("goals:detail", args=[goal.pk]))
        self.assertEqual(goal.title, "Photography")
        topics = list(goal.topics.values_list("title", "estimated_minutes", "priority"))
        self.assertEqual(topics, [("Light", 45, 3), ("Lenses", 30, 2), ("Editing", 60, 1)])
        self.assertGreater(goal.target_date, goal.start_date)
        self.assertTrue(StudySession.objects.filter(user=self.user, goal=goal).exists())
        self.assertIsNotNone(get_profile(self.user).reminder_time)
        self.assertContains(response, "The topic list was made by AI")

    def test_a_saved_course_is_used_again(self):
        self.start()
        other = make_user("ravi@example.com")
        services.start_course(other, "PHOTOGRAPHY")
        self.assertEqual(self.ai.call_count, 1)
        self.assertEqual(Course.objects.count(), 1)
        self.assertEqual(LearningGoal.objects.count(), 2)

    def test_the_same_course_is_not_added_twice(self):
        self.start()
        response, _ = self.start()
        self.assertContains(response, "You already have this course")
        self.assertEqual(LearningGoal.objects.count(), 1)

    def test_a_ready_syllabus_needs_no_ai(self):
        load_small_library()
        _, goal = self.start("python")
        self.assertEqual(goal.title, "Python for beginners")
        self.assertIsNotNone(goal.topics.first().catalog_topic)
        self.ai.assert_not_called()

    def test_failures_leave_nothing_behind(self):
        self.assertContains(self.start("  ")[0], "Write or say what you want to learn")
        self.ai.side_effect = CannotTeach
        response, _ = self.start("something bad")
        self.assertContains(response, "I cannot make a course for this")
        self.assertContains(response, 'value="something bad"')
        with override_settings(GEMINI_API_KEY=""):
            self.assertContains(self.start("chess")[0], "The AI teacher is not connected yet")
        self.assertFalse(LearningGoal.objects.exists())

    def test_the_ai_says_no(self):
        self.ai.side_effect = lambda prompt, clean: (clean({"can_teach": False}), "test")
        with self.assertRaises(CannotTeach):
            services.start_course(self.user, "nonsense")

    @override_settings(AI_DAILY_LIMIT=1)
    def test_daily_limit(self):
        services.start_course(self.user, "photography")
        with self.assertRaises(DailyLimit):
            services.start_course(self.user, "chess")
        services.start_course(make_user("ravi@example.com"), "chess")

    def test_the_name_and_email_are_not_sent(self):
        self.start()
        prompt = self.ai.call_args.args[0]
        self.assertIn("photography", prompt)
        self.assertNotIn(self.user.email, prompt)


class NotesTests(FlowTestCase):
    def setUp(self):
        super().setUp()
        _, self.goal = self.start()
        self.topic = self.goal.topics.first()
        self.url = self.notes_url(self.topic)

    def test_opening_the_page_asks_for_the_notes_once(self):
        calls = self.ai.call_count
        self.assertContains(self.client.get(self.url), "data-auto")
        self.assertEqual(self.ai.call_count, calls, "GET must not change anything")
        response = self.client.post(self.url, {"action": "notes"}, follow=True)
        self.assertContains(response, "What is it?")
        self.assertContains(response, "&lt;script&gt;x&lt;/script&gt;")
        self.assertContains(response, "Written by AI")
        self.assertNotContains(response, "data-auto")
        self.client.post(self.url, {"action": "notes"})
        self.assertEqual(self.ai.call_count, calls + 1)

    def test_no_endless_loop_after_an_error(self):
        self.ai.side_effect = DailyLimit
        response = self.client.post(self.url, {"action": "notes"}, follow=True)
        self.assertContains(response, "today&#x27;s limit")
        self.assertNotContains(response, "data-auto")

    def test_easier_explanation(self):
        save_note(self.topic)
        response = self.client.post(self.url, {"action": "easy"}, follow=True)
        self.assertContains(response, "The same topic, much easier")
        self.assertEqual(TopicNote.objects.filter(style="easy").count(), 1)

    def test_questions_are_private(self):
        save_note(self.topic)
        data = {"action": "ask", "question": "Why is light <b>white</b>?"}
        response = self.client.post(self.url, data, follow=True)
        self.assertContains(response, "Why is light &lt;b&gt;white&lt;/b&gt;?")
        self.assertEqual(Question.objects.get().user, self.user)
        self.assertFalse(admin.site.is_registered(Question))
        self.assertNotIn("white", str(Question.objects.get()))

        self.client.force_login(make_user("ravi@example.com"))
        self.assertEqual(self.client.get(self.url).status_code, 404)
        for action in ("notes", "easy", "ask", "done"):
            response = self.client.post(self.url, {"action": action, "question": "x"})
            self.assertEqual(response.status_code, 404)

    def test_understood_goes_to_the_next_topic(self):
        following = self.goal.topics.all()[1]
        response = self.client.post(self.url, {"action": "done"})
        self.assertRedirects(response, self.notes_url(following))
        self.topic.refresh_from_db()
        self.assertEqual(self.topic.status, LearningTopic.Status.COMPLETED)
        future = StudySession.objects.filter(topic=self.topic, status="planned", kind="study")
        self.assertFalse(future.exists())
        page = self.client.get(reverse("goals:detail", args=[self.goal.pk]))
        self.assertEqual(page.context["next_topic"], following)

    def test_the_last_topic_ends_at_the_course(self):
        for topic in self.goal.topics.all():
            response = self.client.post(self.notes_url(topic), {"action": "done"})
        self.assertRedirects(response, reverse("goals:detail", args=[self.goal.pk]))

    def test_notes_follow_the_language(self):
        save_note(self.topic, "en")
        set_language(self.user, "hi")
        self.assertContains(self.client.get(self.url), "data-auto")
        with translation.override("hi"):
            self.assertEqual(services.make_note(self.user, self.topic).language, "hi")

    def test_a_renamed_goal_keeps_its_notes(self):
        note = save_note(self.topic)
        LearningGoal.objects.update(title="My camera")
        self.assertEqual(self.client.get(self.url).context["note"], note)

    def test_exams_get_no_invented_numbers(self):
        self.assertNotContains(self.client.get(self.url), "Past exams")
        Course.objects.update(is_exam=True)
        self.assertContains(self.client.get(self.url), "has not been counted")

    def test_requests_are_counted_without_the_text(self):
        names = {field.name for field in AiRequest._meta.get_fields()}
        self.assertEqual(names, {"id", "user", "created_at"})
