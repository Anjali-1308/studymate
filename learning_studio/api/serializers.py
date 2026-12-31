from rest_framework import serializers

from accounts.models import Level
from learning_studio.models import (
    ContentReport,
    ContentSection,
    GameRound,
    QuizAttempt,
    UserNote,
)
from learning_studio.notes import REVISION_PAUSES, topics_of


class LessonListSerializer(serializers.Serializer):
    slug = serializers.CharField(source="lesson.slug")
    title = serializers.CharField(source="lesson.title")
    language = serializers.CharField(source="lesson.language")
    is_completed = serializers.BooleanField()


class SectionSerializer(serializers.ModelSerializer):
    """Without the right answer: that comes only after answering."""

    class Meta:
        model = ContentSection
        fields = ("id", "kind", "title", "body", "code", "output", "options")
        read_only_fields = fields


class AnswersSerializer(serializers.Serializer):
    answers = serializers.DictField(
        child=serializers.IntegerField(min_value=0), allow_empty=True, required=False
    )

    def validate_answers(self, answers):
        if not all(key.isdecimal() for key in answers):
            raise serializers.ValidationError("Use section ids as keys.")
        return {int(key): value for key, value in answers.items()}


class QuizStartSerializer(serializers.Serializer):
    level = serializers.ChoiceField(choices=Level.choices, required=False, allow_blank=True)
    is_timed = serializers.BooleanField(default=False)


class QuizAnswerSerializer(serializers.Serializer):
    question = serializers.IntegerField(min_value=1)
    option = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class QuizAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuizAttempt
        fields = (
            "id",
            "level",
            "is_timed",
            "score",
            "total",
            "percent",
            "is_passed",
            "started_at",
            "finished_at",
        )
        read_only_fields = fields


class CardReviewSerializer(serializers.Serializer):
    card = serializers.SlugField(max_length=80)
    is_known = serializers.BooleanField()


class GameStartSerializer(serializers.Serializer):
    game = serializers.ChoiceField(choices=GameRound.Game.choices)


class GameRoundSerializer(serializers.ModelSerializer):
    class Meta:
        model = GameRound
        fields = ("id", "game", "score", "total", "points", "started_at", "ends_at", "finished_at")
        read_only_fields = fields


class ExerciseAnswerSerializer(serializers.Serializer):
    text = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    choices = serializers.ListField(
        child=serializers.IntegerField(min_value=0), required=False, max_length=50
    )
    line = serializers.IntegerField(required=False, min_value=1)


class RoundAnswerSerializer(ExerciseAnswerSerializer):
    submission = serializers.IntegerField(min_value=1)


class NoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserNote
        fields = ("id", "topic", "title", "body", "revise_on", "created_at", "updated_at")
        read_only_fields = ("id", "revise_on", "created_at", "updated_at")

    def get_fields(self):
        fields = super().get_fields()
        # Topics of other users look like topics that do not exist.
        fields["topic"].queryset = topics_of(self.context["request"].user)
        return fields


class NoteRevisionSerializer(serializers.Serializer):
    days = serializers.ChoiceField(choices=(0, *REVISION_PAUSES))


class ReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContentReport
        fields = ("id", "kind", "object_id", "reason", "message", "status", "created_at")
        read_only_fields = ("id", "status", "created_at")
