from django.conf import settings
from django.db import models
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _


class PointTransaction(models.Model):
    """Points for one thing the learner did. Nothing is paid twice."""

    class Reason(models.TextChoices):
        SESSION = "session", _("Study session")
        LESSON = "lesson", _("Lesson")
        QUIZ = "quiz", _("Quiz passed")
        FLASHCARDS = "flashcards", _("Flashcards")
        EXERCISE = "exercise", _("Exercise")
        TOPIC = "topic", _("Topic finished")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="point_transactions"
    )
    reason = models.CharField(max_length=20, choices=Reason.choices)
    points = models.PositiveSmallIntegerField()
    event_key = models.CharField(max_length=160)
    # In the learner's timezone, for the daily limit.
    local_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "reason", "local_date"], name="points_by_reason")]
        constraints = [
            models.UniqueConstraint(fields=["user", "event_key"], name="points_only_once")
        ]

    def __str__(self):
        return f"{self.points} points for user {self.user_id}"


class Achievement(models.Model):
    """A badge. Administrators can add more, change the goal or switch one off."""

    class Metric(models.TextChoices):
        POINTS = "points", _("Points")
        LESSONS = "lesson", _("Lessons finished")
        QUIZZES = "quiz", _("Quizzes passed")
        EXERCISES = "exercise", _("Exercises solved")
        TOPICS = "topic", _("Topics finished")
        HOURS = "hours", _("Study hours")
        DAILY_STREAK = "daily_streak", _("Daily streak")
        WEEKLY_STREAK = "weekly_streak", _("Weekly streak")

    slug = models.SlugField(max_length=80, unique=True)
    title = models.CharField(max_length=100)
    title_hi = models.CharField(max_length=100, blank=True)
    metric = models.CharField(max_length=20, choices=Metric.choices)
    threshold = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["metric", "threshold", "id"]

    def __str__(self):
        return self.title

    @property
    def local_title(self):
        return self.title_hi if get_language() == "hi" and self.title_hi else self.title


class UserAchievement(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="achievements"
    )
    achievement = models.ForeignKey(
        Achievement, on_delete=models.PROTECT, related_name="user_achievements"
    )
    earned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-earned_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "achievement"], name="badge_only_once")
        ]

    def __str__(self):
        return f"Badge {self.achievement_id} of user {self.user_id}"
