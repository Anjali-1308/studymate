import datetime
from io import StringIO
from unittest import mock
from zoneinfo import ZoneInfo

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from accounts.profile_services import get_availability, get_profile, set_language
from goals.models import LearningGoal
from learning_studio import notes
from learning_studio.models import FlashcardProgress, QuizAttempt
from notifications import services
from notifications.models import Kind, Notification
from notifications.rules import users_with_reminders
from planner.models import StudySession
from planner.tests.test_timetable import PlannerTestMixin
from progress.services import record_activity

INDIA = ZoneInfo("Asia/Kolkata")
SIX = datetime.time(18, 0)


class NotificationTestMixin(PlannerTestMixin):
    """The goal starts on self.start, two days after the test runs."""

    def setUp(self):
        super().setUp()
        self.set_time(datetime.time(7, 30))

    def set_time(self, value):
        profile = get_profile(self.user)
        profile.reminder_time = value
        profile.save()

    def at(self, hour, minute=0, day=0):
        """Let the clock show this time in India."""
        date = self.start + datetime.timedelta(days=day)
        now = datetime.datetime.combine(date, datetime.time(hour, minute), tzinfo=INDIA)
        return mock.patch("django.utils.timezone.now", return_value=now.astimezone(datetime.UTC))

    def run_at(self, hour, minute=0, day=0, user=None):
        """The kinds of the notifications that are new at this time."""
        user = User.objects.get(pk=(user or self.user).pk)
        before = set(Notification.objects.values_list("pk", flat=True))
        with self.at(hour, minute, day):
            services.create_notifications(user)
        return sorted(Notification.objects.exclude(pk__in=before).values_list("kind", flat=True))

    def make_notification(self, user=None, **data):
        defaults = {
            "kind": "daily",
            "data": {"sessions": 2},
            "path": reverse("dashboard:home"),
            "event_key": f"test:{Notification.objects.count()}",
        }
        return Notification.objects.create(user=user or self.user, **{**defaults, **data})


class DailyTests(NotificationTestMixin, TestCase):
    def test_once_at_the_chosen_time(self):
        self.assertEqual(self.run_at(7, 29), [])
        self.assertEqual(self.run_at(7, 30), ["daily"])
        self.assertEqual(self.run_at(7, 35), [])
        self.assertEqual(self.run_at(9, 30, day=1), [])
        self.assertEqual(self.run_at(9, 29, day=1), ["daily"])

    def test_not_without_a_time_or_a_goal(self):
        self.set_time(None)
        self.assertEqual(self.run_at(7, 30), [])
        self.set_time(datetime.time(7, 30))
        LearningGoal.objects.update(status="paused")
        self.assertEqual(self.run_at(7, 30), [])

    def test_not_on_free_days_or_after_studying(self):
        get_availability(self.user)
        free = self.user.availability.filter(weekday=self.start.weekday())
        free.update(is_active=False)
        self.assertEqual(self.run_at(7, 30), [])
        free.update(is_active=True)
        with self.at(6):
            record_activity(self.user, kind="lesson", event_key="lesson:1")
        self.assertEqual(self.run_at(7, 30), [])


class SessionTests(NotificationTestMixin, TestCase):
    def test_only_the_first_session_of_a_block(self):
        for hour, minute in ((18, 0), (18, 20), (20, 0)):
            self.add_own(time=datetime.time(hour, minute))
        self.assertEqual(self.run_at(17, 40), [])
        self.assertEqual(self.run_at(17, 45), ["upcoming"])
        self.assertEqual(self.run_at(17, 50), [])
        self.assertEqual(self.run_at(18, 10), [])
        self.assertEqual(self.run_at(19, 50), ["upcoming"])
        self.assertEqual(Notification.objects.last().data, {"topic": "Variables", "time": "18:00"})

    def test_missed_sessions_in_the_evening(self):
        self.add_own()
        StudySession.objects.update(status="missed")
        self.assertEqual(self.run_at(20, 59), [])
        self.assertEqual(self.run_at(21), ["missed"])
        self.assertEqual(self.run_at(21, 5), [])
        # The next evening the old session is no news any more.
        self.assertEqual(self.run_at(21, day=1), [])


class MorningTests(NotificationTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.set_time(None)

    def test_revision(self):
        self.assertEqual(self.run_at(9), [])
        note = notes.create_note(self.user, title="Loops")
        note.revise_on = self.start
        note.save()
        self.assertEqual(self.run_at(9), ["revision"])
        self.assertEqual(Notification.objects.get().path, reverse("learning_studio:notes"))
        FlashcardProgress.objects.create(
            user=self.user,
            topic=self.first,
            card_slug="card-1",
            due_date=self.start,
            reviewed_at=datetime.datetime.now(datetime.UTC),
        )
        self.assertEqual(self.run_at(9, day=1), ["revision"])
        latest = Notification.objects.order_by("-pk").first()
        self.assertEqual(latest.data, {"cards": 1, "notes": 1})
        self.assertIn("/cards/", latest.path)

    def test_deadline(self):
        # The goal ends 60 days after its start.
        found = [day for day in range(50, 62) if self.run_at(9, day=day)]
        self.assertEqual(found, [53, 57, 59, 60])

    def test_quiz_once_a_week(self):
        attempt = QuizAttempt.objects.create(user=self.user, topic=self.first, score=1, total=6)
        with self.at(9):
            attempt.finished_at = services.timezone.now()
            attempt.save()
        found = [day for day in range(10) if self.run_at(10, day=day)]
        self.assertEqual(found[0], 2)
        days = [self.start + datetime.timedelta(days=day) for day in found]
        self.assertEqual(len({day.isocalendar()[:2] for day in days}), len(days))


class PreferenceTests(NotificationTestMixin, TestCase):
    def test_defaults(self):
        email = {item.kind for item in services.preferences_for_user(self.user) if item.email}
        self.assertEqual(email, {"daily", "deadline"})

    def test_switched_off(self):
        services.set_preferences(self.user, {"daily": (False, False)})
        self.assertEqual(self.run_at(7, 30), [])

    def test_only_by_email(self):
        services.set_preferences(self.user, {"daily": (False, True)})
        self.assertEqual(self.run_at(7, 30), ["daily"])
        self.assertEqual(services.unread_count(self.user), 0)
        self.assertNotContains(self.client.get(reverse("notifications:list")), "Time to study")

    def test_page(self):
        url = reverse("notifications:preferences")
        self.assertContains(self.client.get(url), "Daily study reminder")
        self.assertRedirects(self.client.post(url, {"quiz-email": "on"}), url)
        found = {
            item.kind: (item.in_app, item.email)
            for item in services.preferences_for_user(self.user)
        }
        self.assertEqual((found["quiz"], found["daily"]), ((False, True), (False, False)))
        self.assertEqual(len(services.preferences_for_user(self.other)), len(Kind))
        self.assertFalse(self.other.notification_preferences.exists())


class EmailTests(NotificationTestMixin, TestCase):
    def waiting(self, user=None, **data):
        return self.make_notification(user, email_state="pending", **data)

    def test_one_email_for_all_reminders(self):
        self.waiting()
        self.waiting(kind="quiz", data={"topic": "Loops"})
        self.waiting(self.other)
        self.make_notification()
        self.assertEqual(services.send_emails(), 2)
        self.assertEqual(services.send_emails(), 0)
        message = next(item for item in mail.outbox if item.to == [self.user.email])
        self.assertEqual(message.subject, "Your reminders for today")
        self.assertIn("Sessions planned for today: 2.", message.body)
        self.assertIn("The last quiz about Loops", message.body)
        self.assertIn("http://testserver/dashboard/", message.body)
        self.assertEqual(Notification.objects.filter(email_state="sent").count(), 3)

    def test_in_the_language_of_the_learner(self):
        set_language(self.user, "hi")
        self.waiting()
        services.send_emails()
        self.assertEqual(mail.outbox[0].subject, "पढ़ाई का समय")

    def test_three_attempts(self):
        notification = self.waiting()
        with (
            mock.patch("notifications.services.EmailMessage.send", side_effect=OSError),
            self.assertLogs("notifications.services", "ERROR"),
        ):
            for state in ("pending", "pending", "failed"):
                self.assertEqual(services.send_emails(), 0)
                notification.refresh_from_db()
                self.assertEqual(notification.email_state, state)

    def test_old_emails_are_not_sent_any_more(self):
        notification = self.waiting()
        old = notification.created_at - datetime.timedelta(hours=4)
        Notification.objects.update(created_at=old)
        self.assertEqual(services.send_emails(), 0)

    def test_link_turns_emails_off_without_a_login(self):
        self.waiting()
        waiting = self.waiting(kind="quiz", data={"topic": "Loops"})
        services.send_emails()
        path = mail.outbox[0].extra_headers["List-Unsubscribe"].strip("<>")
        path = path.removeprefix("http://testserver")
        Notification.objects.filter(pk=waiting.pk).update(email_state="pending")
        self.client.logout()
        self.assertContains(self.client.get(path), "Do you want to turn off")
        self.assertTrue(any(i.email for i in services.preferences_for_user(self.user)))
        self.assertContains(self.client.post(path), "You will not get any more")
        self.assertFalse(any(i.email for i in services.preferences_for_user(self.user)))
        self.assertTrue(any(i.email for i in services.preferences_for_user(self.other)))
        self.assertEqual(services.send_emails(), 0)
        self.assertEqual(self.client.get(f"{path[:-1]}x/").status_code, 404)


class CommandTests(NotificationTestMixin, TestCase):
    def test_everything_in_one_run(self):
        User.objects.filter(pk=self.other.pk).update(email_verified_at=None)
        old = self.make_notification()
        Notification.objects.update(created_at=old.created_at - datetime.timedelta(days=99))
        out = StringIO()
        with self.at(7, 30):
            call_command("send_reminders", stdout=out)
        self.assertIn("1 notifications created, 1 emails sent.", out.getvalue())
        self.assertEqual(Notification.objects.get().user, self.user)
        self.assertEqual([item.to for item in mail.outbox], [[self.user.email]])

    def test_one_problem_does_not_stop_the_others(self):
        make = services.create_notifications
        self.make_planned_goal(self.other)

        def broken(user):
            if user == self.other:
                raise ValueError
            return make(user)

        with (
            self.at(7, 30),
            mock.patch("notifications.services.create_notifications", broken),
            self.assertLogs("notifications.services", "ERROR"),
        ):
            self.assertEqual(services.create_for_everyone(), 1)


class RelevantUsersTests(NotificationTestMixin, TestCase):
    def test_only_learners_with_an_active_goal_or_a_note_to_revise(self):
        self.assertEqual(list(users_with_reminders()), [self.user])
        LearningGoal.objects.update(status="paused")
        self.assertEqual(list(users_with_reminders()), [])
        note = notes.create_note(self.other, title="Loops")
        notes.plan_revision(self.other, note.pk, 7)
        self.assertEqual(list(users_with_reminders()), [self.other])


class PageTests(NotificationTestMixin, TestCase):
    def test_open_and_mark_all(self):
        url = reverse("notifications:list")
        first = self.make_notification()
        self.make_notification(kind="upcoming", data={"topic": "<b>x</b>", "time": "18:00"})
        response = self.client.get(url)
        self.assertContains(response, "Time to study")
        self.assertNotContains(response, "<b>x</b>")
        self.assertEqual(services.unread_count(self.user), 2)
        response = self.client.post(reverse("notifications:open", args=[first.pk]))
        self.assertRedirects(response, reverse("dashboard:home"))
        self.assertEqual(services.unread_count(self.user), 1)
        self.assertRedirects(self.client.post(url), url)
        self.assertEqual(services.unread_count(self.user), 0)

    def test_text_for_every_kind_in_both_languages(self):
        for kind, data in (
            ("missed", {"sessions": 1}),
            ("revision", {"cards": 3, "notes": 0}),
            ("deadline", {"goal": "100% Python", "date": "2027-01-31"}),
            ("quiz", {"topic": "Loops"}),
        ):
            self.make_notification(kind=kind, data=data)
        url = reverse("notifications:list")
        self.assertContains(self.client.get(url), "100% Python: the target date is 31 January 2027")
        set_language(self.user, "hi")
        self.assertContains(self.client.get(url), "आपका लक्ष्य जल्द पूरा होने वाला है")

    def test_other_users(self):
        foreign = self.make_notification(self.other)
        response = self.client.get(reverse("notifications:list"))
        self.assertContains(response, "You have no notifications.")
        url = reverse("notifications:open", args=[foreign.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.post(reverse("notifications:list"))
        self.assertEqual(services.unread_count(self.other), 1)

    def test_login_is_required(self):
        self.client.logout()
        for name in ("list", "preferences"):
            url = reverse(f"notifications:{name}")
            self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")


class ApiTests(NotificationTestMixin, APITestCase):
    def test_list_and_read(self):
        mine = self.make_notification()
        foreign = self.make_notification(self.other)
        url = reverse("notifications_api:list")
        data = self.client.get(url).json()
        self.assertEqual((data["unread"], len(data["items"])), (1, 1))
        read = reverse("notifications_api:read")
        self.client.post(read, {"id": foreign.pk}, format="json")
        self.assertEqual(services.unread_count(self.other), 1)
        response = self.client.post(read, {"id": mine.pk}, format="json")
        self.assertEqual(response.json(), {"unread": 0})

    def test_preferences(self):
        url = reverse("notifications_api:preferences")
        change = [{"kind": "daily", "in_app": True, "email": False}]
        found = self.client.patch(url, change, format="json").json()
        self.assertEqual((len(found), found[0]), (len(Kind), change[0]))
        bad = [{"kind": "x", "in_app": True, "email": False}]
        self.assertEqual(self.client.patch(url, bad, format="json").status_code, 400)

    def test_guests(self):
        self.client.logout()
        for name in ("list", "preferences"):
            url = reverse(f"notifications_api:{name}")
            self.assertEqual(self.client.get(url).status_code, 403)
