from rest_framework import serializers

from learning_studio.models import ContentSection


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
