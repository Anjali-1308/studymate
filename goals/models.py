from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from accounts.models import Level


class LearningGoal(models.Model):
    class PlanningMode(models.TextChoices):
        MANUAL = "manual", _("I add my own topics")
        SUGGESTED = "suggested", _("Suggest topics for me")

    class Status(models.TextChoices):
        ACTIVE = "active", _("Active")
        PAUSED = "paused", _("Paused")
        COMPLETED = "completed", _("Completed")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="goals"
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, max_length=2000)
    subject = models.CharField(max_length=100)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    start_date = models.DateField()
    target_date = models.DateField()
    daily_minutes = models.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(5), MaxValueValidator(720)]
    )
    planning_mode = models.CharField(
        max_length=20, choices=PlanningMode.choices, default=PlanningMode.MANUAL
    )
    # Changed only through services.change_status().
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["target_date", "id"]
        indexes = [models.Index(fields=["user", "status"], name="goal_user_status")]
        constraints = [
            models.CheckConstraint(
                condition=Q(target_date__gte=F("start_date")),
                name="goal_target_not_before_start",
            )
        ]

    def __str__(self):
        return self.title
