from django.conf import settings
from django.db import models

from accounts.models import Language
from goals.models import LearningGoal, LearningTopic


class SavedAnswer(models.Model):
    """Made by the AI once and then used for everybody. Says nothing about who asked."""

    # A hash, because MySQL treats many different Hindi and accented texts as equal.
    key = models.CharField(max_length=64)
    language = models.CharField(max_length=8, choices=Language.choices)
    ai_model = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Course(SavedAnswer):
    title = models.CharField(max_length=100)
    summary = models.TextField(blank=True)
    is_exam = models.BooleanField(default=False)
    topics = models.JSONField()

    class Meta:
        ordering = ["title", "id"]
        constraints = [models.UniqueConstraint(fields=["key", "language"], name="course_once")]

    def __str__(self):
        return self.title


class CourseGoal(models.Model):
    """Remembers which AI course a goal was made from."""

    goal = models.OneToOneField(LearningGoal, on_delete=models.CASCADE, related_name="ai_course")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="+")

    def __str__(self):
        return f"Goal {self.goal_id} from course {self.course_id}"


class TopicNote(SavedAnswer):
    class Style(models.TextChoices):
        NOTES = "notes", "Notes"
        EASY = "easy", "Easier explanation"

    style = models.CharField(max_length=10, choices=Style.choices)
    course_title = models.CharField(max_length=200)
    topic_title = models.CharField(max_length=200)
    sections = models.JSONField()

    class Meta:
        ordering = ["course_title", "topic_title", "id"]
        constraints = [
            models.UniqueConstraint(fields=["key", "language", "style"], name="topic_note_once")
        ]

    def __str__(self):
        return f"{self.topic_title} ({self.language})"


class Question(models.Model):
    """Private. Never register this model in the admin site."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_questions"
    )
    topic = models.ForeignKey(LearningTopic, on_delete=models.CASCADE, related_name="ai_questions")
    text = models.TextField(max_length=1000)
    language = models.CharField(max_length=8, choices=Language.choices)
    sections = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Question {self.pk} of user {self.user_id}"


class AiRequest(models.Model):
    """One line for every request to the AI, only to count them."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_requests"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "created_at"], name="ai_requests_by_day")]

    def __str__(self):
        return f"Request {self.pk} of user {self.user_id}"
