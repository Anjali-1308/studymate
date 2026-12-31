from rest_framework import serializers

from planner.models import StudySession


class SessionSerializer(serializers.ModelSerializer):
    topic_title = serializers.CharField(source="topic.title")
    goal_title = serializers.CharField(source="goal.title")

    class Meta:
        model = StudySession
        fields = (
            "id",
            "goal",
            "goal_title",
            "topic",
            "topic_title",
            "kind",
            "starts_at",
            "ends_at",
            "minutes",
            "status",
            "is_locked",
            "is_extra",
            "started_at",
            "studied_minutes",
        )
        read_only_fields = fields


class SessionTimeSerializer(serializers.Serializer):
    date = serializers.DateField()
    start_time = serializers.TimeField()
    minutes = serializers.IntegerField(min_value=5, max_value=240)


class NewSessionSerializer(SessionTimeSerializer):
    topic = serializers.IntegerField()


class DoneSerializer(serializers.Serializer):
    done = serializers.BooleanField()
    minutes = serializers.IntegerField(min_value=1, max_value=720, required=False)


class PeriodSerializer(serializers.Serializer):
    first = serializers.DateField(required=False)
    days = serializers.IntegerField(min_value=1, max_value=62, default=7)


class ForecastSerializer(serializers.Serializer):
    goal = serializers.IntegerField(source="goal.pk")
    goal_title = serializers.CharField(source="goal.title")
    state = serializers.CharField()
    remaining = serializers.IntegerField()
    planned = serializers.IntegerField()
    finish_date = serializers.DateField()
    needed_per_day = serializers.IntegerField()


class TopicSerializer(serializers.Serializer):
    topic = serializers.IntegerField()


class StartSerializer(serializers.Serializer):
    start = serializers.DateTimeField()


class SuggestionSerializer(serializers.Serializer):
    session = SessionSerializer()
    start = serializers.DateTimeField()
