"""Shared content, managed by administrators. Nothing here belongs to a learner."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from accounts.models import Level

MINUTES = [MinValueValidator(5), MaxValueValidator(6000)]


class Priority(models.IntegerChoices):
    LOW = 1, _("Low")
    MEDIUM = 2, _("Medium")
    HIGH = 3, _("High")


class Category(models.TextChoices):
    AI_DATA = "ai-data", _("AI, data and cloud")
    GOVERNMENT = "government", _("Government exams")
    ENTRANCE = "entrance", _("Entrance exams")
    SCHOOL = "school", _("School")
    CODING = "coding", _("Coding and technology")
    COLLEGE = "college", _("College")
    LANGUAGES = "languages", _("Languages")
    SKILLS = "skills", _("Career skills")


class BilingualModel(models.Model):
    """English is required. Hindi is shown to Hindi users when it is filled in."""

    title = models.CharField(max_length=200)
    title_hi = models.CharField(max_length=200, blank=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.title

    @property
    def local_title(self):
        return self.title_hi if get_language() == "hi" and self.title_hi else self.title


class Subject(BilingualModel):
    slug = models.SlugField(max_length=60, unique=True)

    class Meta:
        ordering = ["title"]


class CatalogTopic(BilingualModel):
    """One shared topic. Lessons and quizzes attach here, so exams can share them."""

    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="topics")
    slug = models.SlugField(max_length=80)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    default_minutes = models.PositiveSmallIntegerField(default=60, validators=MINUTES)

    class Meta:
        ordering = ["subject", "title"]
        constraints = [
            models.UniqueConstraint(fields=["subject", "slug"], name="one_topic_slug_per_subject")
        ]


class SyllabusTemplate(BilingualModel):
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="templates")
    slug = models.SlugField(max_length=80, unique=True)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    category = models.CharField(max_length=20, choices=Category.choices, blank=True)
    keywords = models.TextField(
        blank=True,
        help_text="Words people may type, in English, Hindi or Hinglish, separated by spaces.",
    )
    source = models.TextField(
        blank=True, help_text="Where the topic list comes from, and when it was checked."
    )
    needs_check = models.BooleanField(
        default=False,
        help_text="Not yet compared with the official source. Untick it after checking.",
    )
    is_published = models.BooleanField(
        default=False, help_text="Learners see only published syllabi. Review the topics first."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]


class TemplateTopic(models.Model):
    template = models.ForeignKey(SyllabusTemplate, on_delete=models.CASCADE, related_name="items")
    topic = models.ForeignKey(CatalogTopic, on_delete=models.PROTECT, related_name="+")
    sequence = models.PositiveSmallIntegerField(default=0)
    minutes = models.PositiveSmallIntegerField(default=60, validators=MINUTES)
    priority = models.PositiveSmallIntegerField(choices=Priority.choices, default=Priority.MEDIUM)
    prerequisites = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="+")

    class Meta:
        ordering = ["sequence", "id"]
        constraints = [
            models.UniqueConstraint(fields=["template", "topic"], name="topic_once_per_template")
        ]

    def __str__(self):
        return self.topic.title


class SyllabusRequest(models.Model):
    """A search that found nothing. Shows administrators what to add; stores no user."""

    text = models.CharField(max_length=150, unique=True)
    count = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-count", "text"]

    def __str__(self):
        return self.text
