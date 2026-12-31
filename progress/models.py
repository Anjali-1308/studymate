from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from goals.models import LearningTopic


class StudyActivityLog(models.Model):
    """One line for everything a learner finished. Later phases build progress from it."""

    class Kind(models.TextChoices):
        SESSION = "session", _("Study session")
        LESSON = "lesson", _("Lesson")
        QUIZ = "quiz", _("Quiz")
        FLASHCARDS = "flashcards", _("Flashcards")
        GAME = "game", _("Game")
        PRACTICE = "practice", _("Practice")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activity_log"
    )
    # Stays when the topic is deleted, so study hours are never lost.
    topic = models.ForeignKey(
        LearningTopic, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    minutes = models.PositiveSmallIntegerField(default=0)
    # The date in the learner's timezone, for streaks and weekly charts.
    local_date = models.DateField()
    # Names the event, so repeating a request never counts twice.
    event_key = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "local_date"], name="activity_by_date")]
        constraints = [
            models.UniqueConstraint(fields=["user", "event_key"], name="activity_counts_once")
        ]

    def __str__(self):
        return f"{self.kind} of user {self.user_id} on {self.local_date}"
