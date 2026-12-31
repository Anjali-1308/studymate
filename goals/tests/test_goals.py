import datetime
from unittest import mock

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from accounts.profile_services import set_language
from goals import services
from goals.exceptions import DuplicateGoal, InvalidStatusChange
from goals.models import LearningGoal
from goals.selectors import daily_load

Status = LearningGoal.Status


class GoalTestMixin:
    def setUp(self):
        super().setUp()
        self.user = self.make_user("asha@example.com")
        self.other = self.make_user("other@example.com")
        self.client.force_login(self.user)

    def make_user(self, email):
        return User.objects.create_user(
            email=email, password="correct-Horse-battery-9", email_verified_at=timezone.now()
        )

    def data(self, **changes):
        today = timezone.localdate()
        return {
            "title": "Learn Python",
            "description": "",
            "subject": "Python",
            "level": "beginner",
            "start_date": today,
            "target_date": today + datetime.timedelta(days=60),
            "daily_minutes": 30,
            "planning_mode": "manual",
            **changes,
        }

    def make_goal(self, user=None, **changes):
        return services.create_goal(user or self.user, self.data(**changes))


class GoalServiceTests(GoalTestMixin, TestCase):
    def test_status_changes(self):
        goal = self.make_goal()
        for action, status in [
            ("pause", Status.PAUSED),
            ("pause", Status.PAUSED),
            ("resume", Status.ACTIVE),
            ("complete", Status.COMPLETED),
            ("reopen", Status.ACTIVE),
        ]:
            with self.subTest(action=action):
                goal = services.change_status(self.user, goal.pk, action)
                self.assertEqual(goal.status, status)
                self.assertEqual(goal.completed_at is not None, status == Status.COMPLETED)

    def test_impossible_status_changes_are_refused(self):
        goal = self.make_goal()
        services.change_status(self.user, goal.pk, "complete")
        for action in ("pause", "resume", "explode", None):
            with self.subTest(action=action), self.assertRaises(InvalidStatusChange):
                services.change_status(self.user, goal.pk, action)

    def test_double_submission_creates_one_goal(self):
        self.make_goal()
        with self.assertRaises(DuplicateGoal):
            self.make_goal(title="learn PYTHON")
        self.assertEqual(LearningGoal.objects.count(), 1)

    def test_same_title_is_free_for_other_users_and_after_completion(self):
        goal = self.make_goal()
        self.make_goal(self.other)
        services.change_status(self.user, goal.pk, "complete")
        self.make_goal()
        with self.assertRaises(DuplicateGoal):
            services.change_status(self.user, goal.pk, "reopen")

    def test_protected_fields_are_ignored(self):
        data = self.data(status=Status.COMPLETED, user=self.other)
        goal = services.create_goal(self.user, data)
        self.assertEqual((goal.user, goal.status), (self.user, Status.ACTIVE))

    def test_daily_load_counts_active_goals_of_one_user(self):
        self.make_goal(daily_minutes=40)
        second = self.make_goal(title="Learn Java", daily_minutes=40)
        self.make_goal(self.other, daily_minutes=500)
        load = daily_load(self.user)
        self.assertEqual((load.planned, load.limit, load.is_exceeded), (80, 60, True))
        services.change_status(self.user, second.pk, "pause")
        self.assertFalse(daily_load(self.user).is_exceeded)

    def test_database_refuses_a_target_before_the_start(self):
        goal = self.make_goal()
        goal.target_date = goal.start_date - datetime.timedelta(days=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            goal.save()

    def test_deleting_a_user_deletes_their_goals(self):
        self.make_goal()
        self.make_goal(self.other)
        self.user.delete()
        self.assertEqual(LearningGoal.objects.get().user, self.other)


class GoalViewTests(GoalTestMixin, TestCase):
    def test_create_view_edit_delete(self):
        response = self.client.post("/goals/new/", self.data())
        goal = LearningGoal.objects.get()
        self.assertEqual(goal.user, self.user)
        self.assertRedirects(response, f"/goals/{goal.pk}/")
        for url in ("/goals/", "/dashboard/", f"/goals/{goal.pk}/", f"/goals/{goal.pk}/edit/"):
            self.assertContains(self.client.get(url), "Learn Python")

        self.client.post(f"/goals/{goal.pk}/edit/", self.data(title="Master Python"))
        goal.refresh_from_db()
        self.assertEqual(goal.title, "Master Python")

        self.client.get(f"/goals/{goal.pk}/delete/")
        self.assertTrue(LearningGoal.objects.exists(), "Opening the page must not delete")
        self.assertRedirects(self.client.post(f"/goals/{goal.pk}/delete/"), "/goals/")
        self.assertFalse(LearningGoal.objects.exists())

    def test_edit_form_shows_dates_that_browsers_accept(self):
        goal = self.make_goal()
        set_language(self.user, "hi")
        response = self.client.get(f"/goals/{goal.pk}/edit/")
        self.assertContains(response, f'value="{goal.target_date.isoformat()}"')

    def test_invalid_input(self):
        today = timezone.localdate()
        yesterday = today - datetime.timedelta(days=1)
        cases = [
            ("title", {"title": " "}),
            ("daily_minutes", {"daily_minutes": 0}),
            ("target_date", {"target_date": yesterday}),
            ("target_date", {"start_date": yesterday, "target_date": yesterday}),
        ]
        for field, changes in cases:
            with self.subTest(changes=changes):
                response = self.client.post("/goals/new/", self.data(**changes))
                self.assertIn(field, response.context["form"].errors)
        self.assertFalse(LearningGoal.objects.exists())

    def test_duplicate_shows_an_error(self):
        self.make_goal()
        response = self.client.post("/goals/new/", self.data())
        self.assertContains(response, "already have an unfinished goal")

    def test_status_filter_and_buttons(self):
        goal = self.make_goal()
        self.client.post(f"/goals/{goal.pk}/status/", {"action": "pause"})
        self.assertContains(self.client.get("/goals/?status=paused"), "Learn Python")
        self.assertNotContains(self.client.get("/goals/?status=active"), "Learn Python")
        self.assertEqual(self.client.get(f"/goals/{goal.pk}/status/").status_code, 405)
        response = self.client.post(f"/goals/{goal.pk}/status/", {"action": "explode"}, follow=True)
        self.assertContains(response, "This change is not possible")

    def test_warning_when_goals_exceed_the_daily_limit(self):
        self.make_goal(daily_minutes=90)
        self.assertContains(self.client.get("/goals/"), "but your limit is 60")

    def test_text_is_escaped(self):
        self.make_goal(title="<script>x</script>")
        self.assertNotContains(self.client.get("/goals/"), "<script>x</script>")

    def test_today_is_in_the_users_timezone(self):
        # 20:00 UTC on 1 March is already 2 March in India.
        now = datetime.datetime(2030, 3, 1, 20, 0, tzinfo=datetime.UTC)
        with mock.patch("django.utils.timezone.now", return_value=now):
            self.client.force_login(self.user)
            response = self.client.get("/goals/new/")
        self.assertContains(response, 'value="2030-03-02"')

    def test_pages_work_in_hindi(self):
        goal = self.make_goal()
        self.client.post("/accounts/language/", {"language": "hi", "next": "/goals/"})
        self.assertContains(self.client.get("/goals/"), "आपके लक्ष्य")
        self.assertContains(self.client.get(f"/goals/{goal.pk}/"), "सक्रिय")


class GoalIsolationTests(GoalTestMixin, APITestCase):
    """The logged-in user must not read or change another user's goal."""

    def setUp(self):
        super().setUp()
        self.goal = self.make_goal(self.other, title="Private plan")

    def assert_unchanged(self):
        self.goal.refresh_from_db()
        self.assertEqual((self.goal.title, self.goal.status), ("Private plan", Status.ACTIVE))

    def test_web_pages(self):
        for name in ("detail", "edit", "delete"):
            url = reverse(f"goals:{name}", args=[self.goal.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
        for name in ("edit", "delete", "status"):
            url = reverse(f"goals:{name}", args=[self.goal.pk])
            data = {k: str(v) for k, v in self.data(title="Stolen", action="pause").items()}
            response = self.client.post(url, data, format="multipart")
            self.assertEqual(response.status_code, 404)
        self.assert_unchanged()
        for url in ("/goals/", "/dashboard/"):
            self.assertNotContains(self.client.get(url), "Private plan")

    def test_api(self):
        url = f"/api/v1/goals/{self.goal.pk}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"title": "Stolen"}).status_code, 404)
        self.assertEqual(self.client.post(f"{url}status/", {"action": "pause"}).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/goals/").data, [])
        self.assert_unchanged()

    def test_everything_needs_a_login(self):
        self.client.logout()
        for name in ("detail", "edit", "delete"):
            response = self.client.get(reverse(f"goals:{name}", args=[self.goal.pk]))
            self.assertIn("/accounts/login/", response["Location"])
        for url in ("/goals/", "/goals/new/"):
            self.assertIn("/accounts/login/", self.client.get(url)["Location"])
        self.assertEqual(self.client.get("/api/v1/goals/").status_code, 403)


class GoalApiTests(GoalTestMixin, APITestCase):
    url = "/api/v1/goals/"

    def test_create_update_status_delete(self):
        response = self.client.post(self.url, self.data(user=self.other.pk, status="completed"))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "active")
        goal = LearningGoal.objects.get()
        self.assertEqual(goal.user, self.user)

        url = f"{self.url}{goal.pk}/"
        self.assertEqual(self.client.patch(url, {"daily_minutes": 45}).data["daily_minutes"], 45)
        self.assertEqual(
            self.client.post(f"{url}status/", {"action": "pause"}).data["status"], "paused"
        )
        self.assertEqual(len(self.client.get(f"{self.url}?status=paused").data), 1)
        self.assertEqual(self.client.get(f"{self.url}?status=active").data, [])
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_errors(self):
        goal = self.make_goal()
        self.assertEqual(self.client.post(self.url, self.data()).status_code, 409)
        early = goal.start_date - datetime.timedelta(days=1)
        response = self.client.patch(f"{self.url}{goal.pk}/", {"target_date": early})
        self.assertEqual(response.status_code, 400)
        self.assertIn("target_date", response.data)
        status_url = f"{self.url}{goal.pk}/status/"
        self.assertEqual(self.client.post(status_url, {"action": "explode"}).status_code, 400)
        self.assertEqual(self.client.post(status_url, {"action": "reopen"}).status_code, 200)
        self.client.post(status_url, {"action": "complete"})
        self.assertEqual(self.client.post(status_url, {"action": "pause"}).status_code, 409)
