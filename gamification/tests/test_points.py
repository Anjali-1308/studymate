import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from accounts.models import User
from accounts.profile_services import get_availability
from gamification import selectors, services
from gamification.models import Achievement, PointTransaction, UserAchievement
from goals import topic_services
from learning_studio import flashcards, games
from learning_studio.tests.test_games import GameTestMixin, raw_right, raw_wrong
from learning_studio.tests.test_practice import PracticeTestMixin
from planner import services as planner
from planner.tests.test_timetable import PlannerTestMixin
from progress.models import StudyActivityLog
from progress.services import local_date


class PointsTestMixin:
    def points(self, reason=None, user=None):
        found = PointTransaction.objects.filter(user=user or self.user)
        if reason:
            found = found.filter(reason=reason)
        return sum(found.values_list("points", flat=True))

    def badges(self, user=None):
        earned = UserAchievement.objects.filter(user=user or self.user)
        return set(earned.values_list("achievement__slug", flat=True))


class SessionPointsTests(PointsTestMixin, PlannerTestMixin, TestCase):
    def finish(self, day, minutes):
        session, _warnings = self.add_own(day=day)
        planner.set_done(self.user, session.pk, True, studied_minutes=minutes)
        return session

    def test_every_full_quarter_of_an_hour_up_to_the_limit(self):
        self.finish(0, 14)
        self.assertEqual(self.points(), 0)
        self.finish(1, 50)
        self.assertEqual(self.points(), 15)
        self.finish(2, 300)
        self.assertEqual(self.points("session"), 40)
        self.finish(3, 60)
        self.assertEqual(self.points("session"), 40)

    def test_undo_takes_the_points_back(self):
        session = self.finish(0, 30)
        self.assertEqual(self.points(), 10)
        planner.set_done(self.user, session.pk, False)
        self.assertEqual(self.points(), 0)
        planner.set_done(self.user, session.pk, True, studied_minutes=15)
        self.assertEqual(self.points(), 5)

    def test_a_finished_topic_counts_once(self):
        for status in ("completed", "pending", "completed"):
            topic_services.set_status(self.user, self.goal.pk, self.first.pk, status)
        self.assertEqual(self.points("topic"), 50)
        self.assertEqual(self.badges(), {"first-topic"})
        self.assertEqual(self.points(user=self.other), 0)


class LearningPointsTests(PointsTestMixin, PracticeTestMixin, GameTestMixin, TestCase):
    def play_quiz(self, right_count):
        return PracticeTestMixin.play(self, right_count)

    def answer(self, *args, **options):
        # Both parents have a method with this name; quizzes are played here.
        return PracticeTestMixin.answer(self, *args, **options)

    def test_lesson_and_quiz(self):
        self.submit(right=False)
        self.play_quiz(1)
        self.assertEqual(self.points(), 0)
        self.submit()
        self.submit()
        self.assertEqual(self.points("lesson"), 20)
        self.play_quiz(6)
        self.play_quiz(6)
        self.assertEqual(self.points("quiz"), 30)
        # Lesson and quiz together finish the topic.
        self.assertEqual(self.points("topic"), 50)
        self.assertEqual(self.badges(), {"first-lesson", "first-quiz", "first-topic"})

    def test_the_same_topic_in_another_goal_gives_nothing_new(self):
        self.submit()
        goal = self.make_goal(title="Python again")
        topic_services.apply_template(self.user, goal.pk, self.python)
        self.topic = goal.topics.first()
        self.submit()
        self.assertEqual(self.points("lesson"), 20)

    def test_flashcards_once_a_day(self):
        for slug in ("card-1", "card-2"):
            flashcards.review_card(self.user, self.topic, slug, is_known=True)
        self.assertEqual(self.points("flashcards"), 5)

    def test_exercises_once_in_practice_and_games(self):
        exercise = self.exercise("fill")
        for make in (raw_wrong, raw_right, raw_right):
            games.practise(self.user, self.topic, exercise, **make(exercise, exercise.pk))
        self.assertEqual(self.points("exercise"), 5)
        game_round = games.start_round(self.user, self.topic, "fill")
        submission = games.current_submission(self.user, game_round)
        raw = raw_right(exercise, submission.pk)
        games.answer_round(self.user, game_round, submission.pk, **raw)
        self.assertEqual(self.points("exercise"), 5)


class BadgeTests(PointsTestMixin, PlannerTestMixin, TestCase):
    def log(self, *days_ago, user=None):
        today = local_date(self.user)
        for number in days_ago:
            StudyActivityLog.objects.create(
                user=user or self.user,
                kind="lesson",
                minutes=120,
                local_date=today - datetime.timedelta(days=number),
                event_key=f"test:{number}",
            )

    def test_streak_and_hours(self):
        self.log(0, 1, 2, 3, 4)
        self.log(*range(8), user=self.other)
        services.check_achievements(self.user)
        self.assertEqual(self.badges(), {"three-days", "ten-hours"})
        self.assertEqual(services.check_achievements(self.user), [])

    def test_free_days_do_not_end_a_streak(self):
        self.log(0, 2)
        self.assertEqual(selectors.streaks_for_user(self.user).daily, 1)
        free = (local_date(self.user) - datetime.timedelta(days=1)).weekday()
        get_availability(self.user)
        self.user.availability.filter(weekday=free).update(is_active=False)
        self.assertEqual(selectors.streaks_for_user(self.user).daily, 2)

    def test_inactive_badges_are_not_given_but_earned_ones_stay(self):
        self.log(0, 1, 2)
        services.check_achievements(self.user)
        Achievement.objects.update(is_active=False)
        self.log(3, 4, 5, 6)
        self.assertEqual(services.check_achievements(self.user), [])
        shown = selectors.badges_for_user(self.user)
        self.assertEqual([badge.achievement.slug for badge in shown], ["three-days"])

    def test_every_badge_has_a_hindi_name_and_a_working_metric(self):
        metrics = selectors.metrics_for_user(self.user)
        self.assertEqual(Achievement.objects.count(), 16)
        for achievement in Achievement.objects.all():
            self.assertIn(achievement.metric, metrics)
            with translation.override("hi"):
                self.assertEqual(achievement.local_title, achievement.title_hi)

    def test_admin(self):
        self.client.force_login(
            User.objects.create_superuser(
                email="admin@example.com", password="correct-Horse-battery-9"
            )
        )
        url = reverse("admin:gamification_achievement_changelist")
        self.assertContains(self.client.get(url), "First lesson")
