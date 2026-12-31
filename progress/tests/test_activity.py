import datetime
from unittest import mock

from django.test import TestCase

from planner import services as planner
from planner.tests.test_timetable import PlannerTestMixin
from progress.models import StudyActivityLog
from progress.services import record_activity, remove_activity


class ActivityLogTests(PlannerTestMixin, TestCase):
    def test_an_event_counts_once_per_user(self):
        for user in (self.user, self.user, self.other):
            record_activity(user, kind="session", event_key="session:1", minutes=15)
        self.assertEqual(StudyActivityLog.objects.filter(user=self.user).count(), 1)
        self.assertEqual(StudyActivityLog.objects.filter(user=self.other).count(), 1)
        remove_activity(self.user, "session:1")
        self.assertEqual(StudyActivityLog.objects.get().user, self.other)

    def test_date_is_local_to_the_learner(self):
        # 20:00 in UTC is already the next day in India.
        now = datetime.datetime(2027, 1, 5, 20, 0, tzinfo=datetime.UTC)
        with mock.patch("django.utils.timezone.now", return_value=now):
            entry = record_activity(self.user, kind="session", event_key="session:2")
        self.assertEqual(entry.local_date, datetime.date(2027, 1, 6))

    def test_finished_session_is_logged_and_undo_removes_it(self):
        session, _warning = self.add_own()
        planner.set_done(self.user, session.pk, True, studied_minutes=40)
        entry = StudyActivityLog.objects.get()
        self.assertEqual((entry.minutes, entry.topic, entry.kind), (40, self.first, "session"))
        planner.set_done(self.user, session.pk, False)
        self.assertFalse(StudyActivityLog.objects.exists())

    def test_hours_stay_when_the_topic_is_deleted(self):
        session, _warning = self.add_own()
        planner.set_done(self.user, session.pk, True)
        self.first.delete()
        entry = StudyActivityLog.objects.get()
        self.assertEqual((entry.minutes, entry.topic), (15, None))
