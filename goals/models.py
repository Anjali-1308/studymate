from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from accounts.models import Level
from syllabus.models import MINUTES, CatalogTopic, Priority, Subject, SyllabusTemplate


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
    # Set when the typed subject matches a shared one.
    catalog_subject = models.ForeignKey(
        Subject, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    template = models.ForeignKey(
        SyllabusTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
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

    @property
    def progress_percent(self):
        """Completed topics, weighted by their minutes. Uses the selector's totals if present."""
        if not hasattr(self, "total_minutes"):
            totals = LearningGoal.objects.filter(pk=self.pk).aggregate(**PROGRESS_TOTALS)
            total, done = totals["total_minutes"], totals["done_minutes"]
        else:
            total, done = self.total_minutes, self.done_minutes
        return 100 * (done or 0) // total if total else 0


class LearningTopic(models.Model):
    """A learner's own copy of a topic. Changing it never changes shared content."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Not started")
        IN_PROGRESS = "in_progress", _("In progress")
        COMPLETED = "completed", _("Completed")

    goal = models.ForeignKey(LearningGoal, on_delete=models.CASCADE, related_name="topics")
    # Leads to the shared lessons. Empty for topics the learner made up.
    catalog_topic = models.ForeignKey(
        CatalogTopic, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, max_length=2000)
    estimated_minutes = models.PositiveSmallIntegerField(default=60, validators=MINUTES)
    priority = models.PositiveSmallIntegerField(choices=Priority.choices, default=Priority.MEDIUM)
    sequence = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sequence", "id"]

    def __str__(self):
        return self.title


class TopicPrerequisite(models.Model):
    """The topic can be planned only after the topic it requires."""

    topic = models.ForeignKey(
        LearningTopic, on_delete=models.CASCADE, related_name="prerequisite_links"
    )
    requires = models.ForeignKey(
        LearningTopic, on_delete=models.CASCADE, related_name="dependent_links"
    )

    class Meta:
        ordering = ["requires__sequence"]
        constraints = [
            models.UniqueConstraint(fields=["topic", "requires"], name="prerequisite_once")
        ]

    def __str__(self):
        return f"{self.topic_id} requires {self.requires_id}"


PROGRESS_TOTALS = {
    "topic_count": models.Count("topics"),
    "done_count": models.Count("topics", filter=Q(topics__status=LearningTopic.Status.COMPLETED)),
    "total_minutes": models.Sum("topics__estimated_minutes"),
    "done_minutes": models.Sum(
        "topics__estimated_minutes", filter=Q(topics__status=LearningTopic.Status.COMPLETED)
    ),
}
