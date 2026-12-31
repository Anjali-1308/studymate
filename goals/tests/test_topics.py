import datetime

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.profile_services import set_language
from goals import services, topic_services
from goals.exceptions import (
    CircularPrerequisite,
    DuplicateTopic,
    InvalidPrerequisite,
    TooManyTopics,
)
from goals.models import LearningGoal, LearningTopic
from goals.selectors import goal_for_user
from syllabus.models import SyllabusRequest, SyllabusTemplate
from syllabus.tests.library import load_small_library

from .test_goals import GoalTestMixin

Status = LearningTopic.Status


class TopicTestMixin(GoalTestMixin):
    def setUp(self):
        super().setUp()
        self.goal = self.make_goal()

    def add(self, title, goal=None, user=None, **changes):
        return topic_services.add_topic(
            user or self.user, (goal or self.goal).pk, {"title": title, **changes}
        )

    def titles(self, goal=None):
        return [topic.title for topic in (goal or self.goal).topics.all()]


class SyllabusTestMixin(TopicTestMixin):
    @classmethod
    def setUpTestData(cls):
        load_small_library()
        cls.python = SyllabusTemplate.objects.get(slug="python-beginner")


class TopicServiceTests(TopicTestMixin, TestCase):
    def test_topics_keep_their_order_and_can_move(self):
        one, two, three = self.add("One"), self.add("Two"), self.add("Three")
        topic_services.move_topic(self.user, self.goal.pk, three.pk, "up")
        self.assertEqual(self.titles(), ["One", "Three", "Two"])
        topic_services.move_topic(self.user, self.goal.pk, one.pk, "up")
        topic_services.move_topic(self.user, self.goal.pk, two.pk, "down")
        self.assertEqual(self.titles(), ["One", "Three", "Two"])
        topic_services.delete_topic(self.user, self.goal.pk, one.pk)
        self.add("Four")
        self.assertEqual(self.titles(), ["Three", "Two", "Four"])

    def test_same_title_only_once_per_goal(self):
        self.add("Loops")
        with self.assertRaises(DuplicateTopic):
            self.add("LOOPS")
        self.add("Loops", goal=self.make_goal(title="Learn Java"))

    def test_add_many_skips_blank_and_repeated_lines(self):
        self.add("Loops")
        count = topic_services.add_many(
            self.user,
            self.goal.pk,
            ["Variables", "", "  loops ", "Functions", "variables"],
            estimated_minutes=30,
        )
        self.assertEqual(count, 2)
        self.assertEqual(self.titles(), ["Loops", "Variables", "Functions"])

    def test_topic_limit(self):
        titles = [f"Topic {number}" for number in range(301)]
        with self.assertRaises(TooManyTopics):
            topic_services.add_many(self.user, self.goal.pk, titles, estimated_minutes=30)
        self.assertEqual(self.titles(), [])

    def test_prerequisites_cannot_loop(self):
        one = self.add("One")
        two = self.add("Two", prerequisites=[one.pk])
        three = self.add("Three", prerequisites=[two.pk])
        for required in (three.pk, two.pk, one.pk):
            with self.subTest(required=required), self.assertRaises(CircularPrerequisite):
                topic_services.update_topic(
                    self.user, self.goal.pk, one.pk, {"prerequisites": [required]}
                )
        topic_services.update_topic(self.user, self.goal.pk, two.pk, {"prerequisites": []})
        topic_services.update_topic(self.user, self.goal.pk, one.pk, {"prerequisites": [two.pk]})
        self.assertEqual(one.prerequisite_links.get().requires, two)

    def test_prerequisites_must_be_in_the_same_goal(self):
        other_goal = self.make_goal(title="Learn Java")
        foreign = self.add("Private", goal=self.make_goal(self.other), user=self.other)
        for required in (self.add("Classes", goal=other_goal).pk, foreign.pk, 999999):
            with self.subTest(required=required), self.assertRaises(InvalidPrerequisite):
                self.add("Topic", prerequisites=[required])
        self.assertEqual(self.titles(), [])

    def test_progress_is_weighted_by_minutes(self):
        self.assertEqual(self.goal.progress_percent, 0)
        short = self.add("Short", estimated_minutes=30)
        self.add("Long", estimated_minutes=90)
        topic_services.set_status(self.user, self.goal.pk, short.pk, Status.COMPLETED)
        goal = goal_for_user(self.user, self.goal.pk)
        self.assertEqual((goal.progress_percent, goal.done_count, goal.topic_count), (25, 1, 2))
        self.assertEqual(LearningGoal.objects.get(pk=goal.pk).progress_percent, 25)
        topic = topic_services.set_status(self.user, goal.pk, short.pk, Status.IN_PROGRESS)
        self.assertIsNone(topic.completed_at)


class ApplySyllabusTests(SyllabusTestMixin, TestCase):
    def test_goal_from_a_syllabus_has_all_topics(self):
        goal = services.create_goal(
            self.user, self.data(title="Python course"), template=self.python
        )
        self.assertEqual(goal.topics.count(), self.python.items.count())
        self.assertEqual(goal.catalog_subject, self.python.subject)
        self.assertEqual((goal.template, goal.planning_mode), (self.python, "suggested"))
        first, second = goal.topics.all()[:2]
        self.assertEqual(first.title, "Introduction and setup")
        self.assertIsNotNone(first.catalog_topic)
        self.assertEqual(second.prerequisite_links.get().requires, first)

    def test_changing_the_copy_leaves_the_syllabus_alone(self):
        topic_services.apply_template(self.user, self.goal.pk, self.python)
        topic = self.goal.topics.first()
        topic_services.update_topic(self.user, self.goal.pk, topic.pk, {"title": "My start"})
        self.assertEqual(self.python.items.first().topic.title, "Introduction and setup")

    def test_applying_twice_adds_nothing(self):
        self.add("loops")
        added = topic_services.apply_template(self.user, self.goal.pk, self.python)
        self.assertEqual(added, self.python.items.count() - 1)
        self.assertEqual(topic_services.apply_template(self.user, self.goal.pk, self.python), 0)

    def test_every_starter_syllabus_can_be_used(self):
        for template in SyllabusTemplate.objects.all():
            with self.subTest(template=template.slug):
                goal = services.create_goal(
                    self.user, self.data(title=template.slug), template=template
                )
                self.assertEqual(goal.topics.count(), template.items.count())

    def test_topics_are_copied_in_the_users_language(self):
        set_language(self.user, "hi")
        self.client.post(f"/goals/{self.goal.pk}/syllabus/", {"template": self.python.pk})
        self.assertEqual(self.goal.topics.first().title, "परिचय और सेटअप")

    def test_typed_subject_is_linked_to_the_shared_one(self):
        self.assertEqual(self.goal.catalog_subject.slug, "python")
        goal = services.update_goal(self.user, self.goal.pk, {"subject": "Guitar"})
        self.assertIsNone(goal.catalog_subject)

    def test_removing_a_syllabus_keeps_the_learners_topics(self):
        topic_services.apply_template(self.user, self.goal.pk, self.python)
        count = self.goal.topics.count()
        self.python.delete()
        self.assertEqual(LearningGoal.objects.get(pk=self.goal.pk).topics.count(), count)


class TopicPageTests(SyllabusTestMixin, TestCase):
    def test_from_search_to_topics(self):
        response = self.client.get("/goals/start/", {"q": "python"})
        self.assertContains(response, "Python for beginners")
        url = f"/goals/new/?template={self.python.pk}"
        self.assertContains(self.client.get(url), 'value="Python for beginners"')
        self.client.post(url, self.data(title="Python for beginners"))
        goal = LearningGoal.objects.get(title="Python for beginners")
        page = self.client.get(f"/goals/{goal.pk}/")
        self.assertContains(page, "Dictionaries and sets")
        self.assertContains(page, "Study first:")

    def test_start_page_lists_categories_before_syllabi(self):
        response = self.client.get("/goals/start/")
        self.assertContains(response, "Government exams (4)")
        self.assertNotContains(response, "SSC CGL Tier 1")
        response = self.client.get(f"/goals/start/?category=government&goal={self.goal.pk}")
        self.assertContains(response, "SSC CGL Tier 1")
        self.assertContains(response, f"category=government&amp;goal={self.goal.pk}")
        self.assertNotContains(response, "Python for beginners")

    def test_suggested_dates_are_valid(self):
        for template in SyllabusTemplate.objects.all():
            response = self.client.get(f"/goals/new/?template={template.pk}")
            initial = response.context["form"].initial
            self.assertGreater(initial["target_date"], initial["start_date"])

    def test_search_without_result_offers_own_topics(self):
        response = self.client.get("/goals/start/", {"q": "Surfing & skating"})
        self.assertContains(response, "There is no ready syllabus for this yet")
        self.assertContains(response, "/goals/new/?title=Surfing%20%26%20skating")
        self.assertEqual(SyllabusRequest.objects.get().text, "surfing & skating")
        self.assertContains(self.client.get("/goals/new/?title=Guitar"), 'value="Guitar"')

    def test_unpublished_syllabus_cannot_be_used(self):
        SyllabusTemplate.objects.update(is_published=False)
        self.assertNotContains(self.client.get("/goals/start/"), "Python for beginners")
        response = self.client.post(
            f"/goals/{self.goal.pk}/syllabus/", {"template": self.python.pk}, follow=True
        )
        self.assertContains(response, "This syllabus is not available.")
        self.assertEqual(self.titles(), [])

    def test_add_edit_and_action_buttons(self):
        base = f"/goals/{self.goal.pk}/topics/"
        data = {"title": "Loops", "description": "", "estimated_minutes": 45, "priority": 3}
        self.assertEqual(self.client.get(f"{base}new/").status_code, 200)
        self.assertRedirects(self.client.post(f"{base}new/", data), f"/goals/{self.goal.pk}/")
        self.assertContains(self.client.post(f"{base}new/", data), "already has a topic")
        self.client.post(f"{base}list/", {"titles": "Lists\nSets", "estimated_minutes": 20})
        self.assertEqual(self.titles(), ["Loops", "Lists", "Sets"])

        loops, lists, _ = self.goal.topics.all()
        self.client.post(
            f"{base}{lists.pk}/edit/", {**data, "title": "Lists", "prerequisites": [loops.pk]}
        )
        self.assertEqual(lists.prerequisite_links.get().requires, loops)
        page = self.client.get(f"{base}{lists.pk}/edit/")
        self.assertContains(page, "checked")

        for action in ("in_progress", "completed", "down", "explode"):
            self.client.post(f"{base}{loops.pk}/action/", {"action": action})
        loops.refresh_from_db()
        self.assertEqual(loops.status, Status.COMPLETED)
        self.assertEqual(self.titles(), ["Lists", "Loops", "Sets"])
        self.client.post(f"{base}{loops.pk}/action/", {"action": "delete"})
        self.assertEqual(self.titles(), ["Lists", "Sets"])

    def test_invalid_topic_shows_errors(self):
        response = self.client.post(
            f"/goals/{self.goal.pk}/topics/new/",
            {"title": "", "estimated_minutes": 1, "priority": 9},
        )
        for field in ("title", "estimated_minutes", "priority"):
            self.assertIn(field, response.context["form"].errors)


class TopicIsolationTests(TopicTestMixin, APITestCase):
    """Another user's topics are out of reach, also through the user's own goal."""

    def setUp(self):
        super().setUp()
        self.private = self.make_goal(self.other, title="Private plan")
        self.topic = self.add("Secret", goal=self.private, user=self.other)

    def assert_unchanged(self):
        self.topic.refresh_from_db()
        self.assertEqual((self.topic.title, self.topic.status), ("Secret", Status.PENDING))
        self.assertEqual(self.private.topics.count(), 1)

    def test_web(self):
        form = {"title": "Stolen", "estimated_minutes": 30, "priority": 1}
        for goal in (self.private, self.goal):
            base = f"/goals/{goal.pk}/topics/{self.topic.pk}/"
            self.assertEqual(self.client.get(f"{base}edit/").status_code, 404)
            response = self.client.post(f"{base}edit/", form, format="multipart")
            self.assertEqual(response.status_code, 404)
            for action in ("completed", "up", "delete", "explode"):
                response = self.client.post(
                    f"{base}action/", {"action": action}, format="multipart"
                )
                self.assertEqual(response.status_code, 404)
        base = f"/goals/{self.private.pk}/"
        for path in ("topics/new/", "topics/list/"):
            self.assertEqual(self.client.get(base + path).status_code, 404)
        bulk = {"titles": "Stolen", "estimated_minutes": 30}
        for path, data in (
            ("topics/new/", form),
            ("topics/list/", bulk),
            ("syllabus/", {"template": 1}),
        ):
            response = self.client.post(base + path, data, format="multipart")
            self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get(f"/goals/start/?goal={self.private.pk}").status_code, 404)
        self.assert_unchanged()

    def test_api(self):
        for goal in (self.private, self.goal):
            url = f"/api/v1/goals/{goal.pk}/topics/{self.topic.pk}/"
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.patch(url, {"title": "Stolen"}).status_code, 404)
            self.assertEqual(self.client.delete(url).status_code, 404)
            response = self.client.post(f"{url}status/", {"status": "completed"})
            self.assertEqual(response.status_code, 404)
            response = self.client.post(f"{url}move/", {"direction": "up"})
            self.assertEqual(response.status_code, 404)
        base = f"/api/v1/goals/{self.private.pk}/"
        self.assertEqual(self.client.get(f"{base}topics/").status_code, 404)
        self.assertEqual(self.client.post(f"{base}topics/", {"title": "X"}).status_code, 404)
        self.assertEqual(self.client.post(f"{base}syllabus/", {"template": 1}).status_code, 404)
        self.assert_unchanged()

    def test_login_is_needed(self):
        self.client.logout()
        for path in ("start/", f"{self.goal.pk}/topics/new/", f"{self.goal.pk}/topics/list/"):
            self.assertIn("/accounts/login/", self.client.get(f"/goals/{path}")["Location"])
        response = self.client.get(f"/api/v1/goals/{self.goal.pk}/topics/")
        self.assertEqual(response.status_code, 403)


class TopicApiTests(SyllabusTestMixin, APITestCase):
    def test_topics(self):
        base = f"/api/v1/goals/{self.goal.pk}/topics/"
        first = self.client.post(base, {"title": "Loops", "estimated_minutes": 30})
        self.assertEqual(first.status_code, 201)
        second = self.client.post(base, {"title": "Lists", "prerequisites": [first.data["id"]]})
        self.assertEqual(second.data["prerequisites"], [first.data["id"]])
        self.assertEqual(self.client.post(base, {"title": "loops"}).status_code, 409)

        url = f"{base}{first.data['id']}/"
        response = self.client.patch(url, {"prerequisites": [second.data["id"]]})
        self.assertEqual(response.data["code"], "circular_prerequisite")
        self.assertEqual(self.client.patch(url, {"priority": 3}).data["priority"], 3)
        self.assertEqual(self.client.post(f"{url}move/", {"direction": "down"}).status_code, 200)
        response = self.client.post(f"{url}status/", {"status": "completed"})
        self.assertEqual(response.data["status"], "completed")
        self.assertEqual([topic["title"] for topic in self.client.get(base).data][0], "Lists")
        goal = self.client.get(f"/api/v1/goals/{self.goal.pk}/").data
        self.assertEqual(goal["progress_percent"], 33)
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_goal_with_a_syllabus(self):
        data = self.data(title="Python course", template=self.python.pk)
        response = self.client.post("/api/v1/goals/", data)
        self.assertEqual(response.status_code, 201)
        goal = LearningGoal.objects.get(title="Python course")
        self.assertEqual(goal.topics.count(), self.python.items.count())
        response = self.client.post("/api/v1/goals/", self.data(title="Other", template=999999))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(LearningGoal.objects.filter(title="Other").exists())
        url = f"/api/v1/goals/{self.goal.pk}/syllabus/"
        self.assertEqual(self.client.post(url, {}).status_code, 400)
        response = self.client.post(url, {"template": self.python.pk})
        self.assertEqual(response.data["added"], self.python.items.count())


class DateTests(SyllabusTestMixin, TestCase):
    def test_target_date_allows_enough_days(self):
        response = self.client.get(f"/goals/new/?template={self.python.pk}")
        initial = response.context["form"].initial
        minutes = sum(self.python.items.values_list("minutes", flat=True))
        days = initial["target_date"] - initial["start_date"]
        self.assertGreaterEqual(days * 30, datetime.timedelta(days=minutes))
        self.assertGreaterEqual(initial["start_date"], timezone.localdate())
