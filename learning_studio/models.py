from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from accounts.models import Language, Level
from goals.models import LearningTopic
from syllabus.models import CatalogTopic


class TopicContent(models.Model):
    """A lesson in one language. Lessons with the same slug are translations of each other."""

    class ReviewStatus(models.TextChoices):
        DRAFT = "draft", _("Draft")
        REVIEWED = "reviewed", _("Reviewed")

    topic = models.ForeignKey(CatalogTopic, on_delete=models.PROTECT, related_name="lessons")
    slug = models.SlugField(max_length=80)
    language = models.CharField(max_length=8, choices=Language.choices)
    title = models.CharField(max_length=200)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    sequence = models.PositiveSmallIntegerField(default=1)
    source = models.TextField(blank=True, help_text="Who wrote it, and from what.")
    review_status = models.CharField(
        max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.DRAFT
    )
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["topic", "sequence", "slug", "language"]
        constraints = [
            models.UniqueConstraint(
                fields=["topic", "slug", "language"], name="one_lesson_per_language"
            )
        ]

    def __str__(self):
        return f"{self.title} ({self.language})"


class ContentSection(models.Model):
    class Kind(models.TextChoices):
        TEXT = "text", _("Explanation")
        EXAMPLE = "example", _("Example")
        DIAGRAM = "diagram", _("Diagram")
        KEY_POINTS = "key_points", _("Key points")
        SUMMARY = "summary", _("Summary")
        CHECK = "check", _("Check yourself")

    content = models.ForeignKey(TopicContent, on_delete=models.CASCADE, related_name="sections")
    sequence = models.PositiveSmallIntegerField(default=1)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.TEXT)
    title = models.CharField(max_length=200, blank=True)
    body = models.TextField(
        blank=True, help_text="Use **bold**, `code` and lines that start with - for a list."
    )
    code = models.TextField(blank=True)
    output = models.TextField(blank=True)
    options = models.JSONField(
        default=list, blank=True, help_text='For a check: a list of answers, such as ["2", "3"].'
    )
    answer = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="For a check: the right answer. The first one is 0."
    )
    explanation = models.TextField(blank=True)

    class Meta:
        ordering = ["sequence", "id"]

    def __str__(self):
        return f"{self.sequence}. {self.kind}"

    def clean(self):
        # Without this, a wrong setting would make a lesson impossible to finish.
        if self.kind != self.Kind.CHECK:
            return
        if not isinstance(self.options, list) or len(self.options) < 2:
            raise ValidationError({"options": "A check needs a list of at least two answers."})
        if self.answer is None or self.answer >= len(self.options):
            raise ValidationError({"answer": "Choose one of the answers. The first one is 0."})


class LearningActivity(models.Model):
    """How far a learner is with a lesson. The language does not matter."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lesson_activities"
    )
    topic = models.ForeignKey(
        LearningTopic, on_delete=models.CASCADE, related_name="lesson_activities"
    )
    lesson_slug = models.SlugField(max_length=80)
    attempts = models.PositiveIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "topic", "lesson_slug"], name="one_activity_per_lesson"
            )
        ]

    def __str__(self):
        return f"Lesson {self.lesson_slug} of user {self.user_id}"
