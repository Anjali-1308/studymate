from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from accounts.models import Language, Level
from goals.models import LearningTopic
from syllabus.models import CatalogTopic


class SharedContent(models.Model):
    """Learning material in one language. The same slug means the same thing translated."""

    class ReviewStatus(models.TextChoices):
        DRAFT = "draft", _("Draft")
        REVIEWED = "reviewed", _("Reviewed")

    slug = models.SlugField(max_length=80)
    language = models.CharField(max_length=8, choices=Language.choices)
    source = models.TextField(blank=True, help_text="Who wrote it, and from what.")
    review_status = models.CharField(
        max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.DRAFT
    )
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TopicContent(SharedContent):
    """A lesson."""

    topic = models.ForeignKey(CatalogTopic, on_delete=models.PROTECT, related_name="lessons")
    title = models.CharField(max_length=200)
    description = models.CharField(max_length=300, blank=True)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    sequence = models.PositiveSmallIntegerField(default=1)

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


# --- Quiz ---------------------------------------------------------------------------


class QuizQuestion(SharedContent):
    class Kind(models.TextChoices):
        MCQ = "mcq", _("Multiple choice")
        TRUE_FALSE = "true_false", _("True or false")

    topic = models.ForeignKey(CatalogTopic, on_delete=models.PROTECT, related_name="quiz_questions")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.MCQ)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    text = models.TextField()
    code = models.TextField(blank=True)
    explanation = models.TextField()

    class Meta:
        ordering = ["topic", "slug", "language"]
        constraints = [
            models.UniqueConstraint(
                fields=["topic", "slug", "language"], name="one_question_per_language"
            )
        ]

    def __str__(self):
        return f"{self.text[:80]} ({self.language})"


class QuizOption(models.Model):
    question = models.ForeignKey(QuizQuestion, on_delete=models.CASCADE, related_name="options")
    text = models.CharField(max_length=300)
    is_correct = models.BooleanField(default=False)
    sequence = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["sequence", "id"]

    def __str__(self):
        return self.text


class QuizAttempt(models.Model):
    """One round of a quiz. Finished attempts stay as history."""

    PASS_PERCENT = 60

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quiz_attempts"
    )
    topic = models.ForeignKey(LearningTopic, on_delete=models.CASCADE, related_name="quiz_attempts")
    # Empty when the learner chose questions of every level.
    level = models.CharField(max_length=20, choices=Level.choices, blank=True)
    is_timed = models.BooleanField(default=False)
    score = models.PositiveSmallIntegerField(default=0)
    total = models.PositiveSmallIntegerField()
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at", "-id"]
        indexes = [models.Index(fields=["user", "topic", "finished_at"], name="attempt_by_topic")]

    def __str__(self):
        return f"Quiz {self.pk} of user {self.user_id}"

    @property
    def percent(self):
        return round(100 * self.score / self.total) if self.total else 0

    @property
    def is_passed(self):
        return 100 * self.score >= self.PASS_PERCENT * self.total


class QuizAnswer(models.Model):
    """A question of an attempt, with the answer once there is one."""

    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name="answers")
    # Unpublish a question instead of deleting it, so that old results stay complete.
    question = models.ForeignKey(QuizQuestion, on_delete=models.PROTECT, related_name="+")
    sequence = models.PositiveSmallIntegerField()
    option = models.ForeignKey(
        QuizOption, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    is_correct = models.BooleanField(default=False)
    is_late = models.BooleanField(default=False)
    shown_at = models.DateTimeField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(fields=["attempt", "sequence"], name="answer_place_once")
        ]

    def __str__(self):
        return f"Question {self.sequence} of quiz {self.attempt_id}"


# --- Flashcards ---------------------------------------------------------------------


class Flashcard(SharedContent):
    topic = models.ForeignKey(CatalogTopic, on_delete=models.PROTECT, related_name="flashcards")
    front = models.CharField(max_length=300)
    back = models.TextField()
    sequence = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["topic", "sequence", "slug", "language"]
        constraints = [
            models.UniqueConstraint(
                fields=["topic", "slug", "language"], name="one_card_per_language"
            )
        ]

    def __str__(self):
        return f"{self.front[:80]} ({self.language})"


class FlashcardProgress(models.Model):
    """When a learner should see a card again. The language does not matter."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="card_progress"
    )
    topic = models.ForeignKey(LearningTopic, on_delete=models.CASCADE, related_name="card_progress")
    card_slug = models.SlugField(max_length=80)
    # The higher the box, the longer the pause until the next review.
    box = models.PositiveSmallIntegerField(default=0)
    due_date = models.DateField()
    known_count = models.PositiveIntegerField(default=0)
    revision_count = models.PositiveIntegerField(default=0)
    reviewed_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "topic", "card_slug"], name="one_progress_per_card"
            )
        ]

    def __str__(self):
        return f"Card {self.card_slug} of user {self.user_id}"

    @property
    def is_difficult(self):
        """Often not known, and not yet known twice in a row since."""
        return self.revision_count >= 2 and self.box < 2


class FlashcardReview(models.Model):
    """The history: one line for every time a card was turned over."""

    progress = models.ForeignKey(
        FlashcardProgress, on_delete=models.CASCADE, related_name="reviews"
    )
    is_known = models.BooleanField()
    reviewed_at = models.DateTimeField()

    class Meta:
        ordering = ["-reviewed_at", "-id"]

    def __str__(self):
        return f"Review of {self.progress_id}"


# --- Games and practice ---------------------------------------------------------------


class PracticeExercise(SharedContent):
    """A task that is checked by comparing. Code from a learner is never run."""

    class Kind(models.TextChoices):
        FILL = "fill", _("Fill in the blank")
        MATCH = "match", _("Match the pairs")
        ARRANGE = "arrange", _("Arrange the steps")
        OUTPUT = "output", _("Guess the output")
        ERROR = "error", _("Find the mistake")

    topic = models.ForeignKey(CatalogTopic, on_delete=models.PROTECT, related_name="exercises")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    text = models.TextField()
    code = models.TextField(blank=True, help_text="The gap of a fill exercise is ___.")
    data = models.JSONField(
        help_text=(
            'fill: {"answers": ["print"]}, match: {"pairs": [["left", "right"]]}, '
            'arrange: {"lines": ["first", "second"]}, output: {"output": "5"}, '
            'error: {"line": 2, "fixed": "the right code"}'
        )
    )
    hint = models.TextField(blank=True)
    explanation = models.TextField()

    class Meta:
        ordering = ["topic", "slug", "language"]
        constraints = [
            models.UniqueConstraint(
                fields=["topic", "slug", "language"], name="one_exercise_per_language"
            )
        ]

    def __str__(self):
        return f"{self.text[:80]} ({self.language})"

    def clean(self):
        data = self.data if isinstance(self.data, dict) else {}
        pairs, lines, line = data.get("pairs"), data.get("lines"), data.get("line")
        is_valid = {
            self.Kind.FILL: _texts(data.get("answers")) and self.code.count("___") == 1,
            self.Kind.MATCH: isinstance(pairs, list)
            and len(pairs) > 1
            and all(_texts(pair) and len(pair) == 2 for pair in pairs),
            self.Kind.ARRANGE: _texts(lines) and len(lines) > 1,
            self.Kind.OUTPUT: _texts([data.get("output")]),
            self.Kind.ERROR: isinstance(line, int) and 1 <= line <= len(self.code.splitlines()),
        }
        if not is_valid.get(self.kind):
            raise ValidationError({"data": "This does not fit the kind of exercise."})


def _texts(value):
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and item.strip() for item in value)
    )


class GameRound(models.Model):
    class Game(models.TextChoices):
        FILL = "fill", _("Fill in the blank")
        MATCH = "match", _("Match the pairs")
        ARRANGE = "arrange", _("Arrange the steps")
        OUTPUT = "output", _("Guess the output")
        ERROR = "error", _("Find the mistake")
        CHALLENGE = "challenge", _("Timed challenge")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="game_rounds"
    )
    topic = models.ForeignKey(LearningTopic, on_delete=models.CASCADE, related_name="game_rounds")
    game = models.CharField(max_length=20, choices=Game.choices)
    score = models.PositiveSmallIntegerField(default=0)
    total = models.PositiveSmallIntegerField()
    points = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(auto_now_add=True)
    # Only for games with a time limit.
    ends_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at", "-id"]
        indexes = [models.Index(fields=["user", "topic", "finished_at"], name="round_by_topic")]

    def __str__(self):
        return f"Game {self.pk} of user {self.user_id}"


class ExerciseSubmission(models.Model):
    """An exercise in a game round, or one answer in practice mode (without a round)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="submissions"
    )
    topic = models.ForeignKey(LearningTopic, on_delete=models.CASCADE, related_name="submissions")
    round = models.ForeignKey(
        GameRound, on_delete=models.CASCADE, null=True, blank=True, related_name="submissions"
    )
    # Unpublish an exercise instead of deleting it, so that old results stay complete.
    exercise = models.ForeignKey(PracticeExercise, on_delete=models.PROTECT, related_name="+")
    sequence = models.PositiveSmallIntegerField(default=1)
    response = models.JSONField(null=True, blank=True)
    used_hint = models.BooleanField(default=False)
    is_correct = models.BooleanField(default=False)
    points = models.PositiveSmallIntegerField(default=0)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["sequence", "id"]
        constraints = [
            # Practice answers have no round, and NULL never collides.
            models.UniqueConstraint(fields=["round", "sequence"], name="place_in_round_once")
        ]

    def __str__(self):
        return f"Exercise {self.exercise_id} of user {self.user_id}"


class GameSetting(models.Model):
    """Changes the defaults of a game. A game without a row uses the defaults."""

    game = models.CharField(max_length=20, choices=GameRound.Game.choices, unique=True)
    is_enabled = models.BooleanField(default=True)
    size = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
        help_text="The most exercises in one round.",
    )
    seconds = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(30), MaxValueValidator(3600)],
        help_text="Time for the whole round. Empty means no time limit.",
    )

    class Meta:
        ordering = ["game"]

    def __str__(self):
        return self.get_game_display()


# --- Notes ----------------------------------------------------------------------------


class UserNote(models.Model):
    """Private. Never register this model in the admin site."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notes"
    )
    # Notes stay when the topic is deleted.
    topic = models.ForeignKey(
        LearningTopic, on_delete=models.SET_NULL, null=True, blank=True, related_name="notes"
    )
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, max_length=20000)
    revise_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        indexes = [
            models.Index(fields=["user", "-updated_at"], name="notes_newest_first"),
            models.Index(fields=["user", "revise_on"], name="notes_to_revise"),
        ]

    def __str__(self):
        # Without the title, so that it never appears in a log.
        return f"Note {self.pk} of user {self.user_id}"


# --- Reports --------------------------------------------------------------------------


class ContentReport(models.Model):
    """A learner found a mistake in shared content."""

    class Kind(models.TextChoices):
        LESSON = "lesson", _("Lesson")
        QUESTION = "question", _("Quiz question")
        CARD = "card", _("Flashcard")
        EXERCISE = "exercise", _("Exercise")

    class Reason(models.TextChoices):
        WRONG = "wrong", _("Something is wrong")
        UNCLEAR = "unclear", _("I do not understand it")
        LANGUAGE = "language", _("Spelling or translation")
        COPYRIGHT = "copyright", _("Copied from somewhere else")
        OTHER = "other", _("Something else")

    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        RESOLVED = "resolved", _("Resolved")
        REJECTED = "rejected", _("Rejected")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="content_reports"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    object_id = models.PositiveBigIntegerField()
    # How the content was called at that time, also after it was changed or deleted.
    title = models.CharField(max_length=200)
    reason = models.CharField(max_length=20, choices=Reason.choices)
    message = models.TextField(blank=True, max_length=1000)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    admin_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["status", "-created_at"], name="reports_by_status"),
            models.Index(fields=["kind", "object_id"], name="reports_of_content"),
        ]

    def __str__(self):
        return f"{self.kind}: {self.title}"
