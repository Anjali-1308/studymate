from rest_framework import serializers

from accounts.models import Level
from learning_studio.models import ContentSection, QuizAttempt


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
