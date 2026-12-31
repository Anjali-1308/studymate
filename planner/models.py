from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from goals.models import LearningGoal, LearningTopic

from . import scheduler


class StudyDay(models.Model):
    """One date in the learner's timezone, with the minute limit it was planned for."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="study_days"
    )
    date = models.DateField()
    limit_minutes = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(fields=["user", "date"], name="one_study_day_per_date")
        ]

    def __str__(self):
        return f"User {self.user_id}, {self.date}"


class StudySession(models.Model):
    class Kind(models.TextChoices):
        STUDY = scheduler.STUDY, _("Study")
        REVISION = scheduler.REVISION, _("Revision")

    class Status(models.TextChoices):
        PLANNED = "planned", _("Planned")
        COMPLETED = "completed", _("Completed")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="study_sessions"
    )
    study_day = models.ForeignKey(StudyDay, on_delete=models.CASCADE, related_name="sessions")
    goal = models.ForeignKey(LearningGoal, on_delete=models.CASCADE, related_name="sessions")
    topic = models.ForeignKey(LearningTopic, on_delete=models.CASCADE, related_name="sessions")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.STUDY)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    minutes = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    # Added or changed by the learner, so a new timetable leaves it alone.
    is_locked = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at"]
        indexes = [models.Index(fields=["user", "status", "starts_at"], name="session_lookup")]
        constraints = [
            models.UniqueConstraint(fields=["user", "starts_at"], name="one_session_per_start"),
            models.CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")), name="session_ends_after_start"
            ),
        ]

    def __str__(self):
        return f"{self.kind} session {self.pk} of user {self.user_id}"

    @property
    def is_completed(self):
        return self.status == self.Status.COMPLETED
