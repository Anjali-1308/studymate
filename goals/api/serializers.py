from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from goals.models import LearningGoal, LearningTopic
from goals.services import EDITABLE_FIELDS, STATUS_ACTIONS, check_dates
from goals.topic_services import EDITABLE_FIELDS as TOPIC_FIELDS


class GoalSerializer(serializers.ModelSerializer):
    progress_percent = serializers.IntegerField(read_only=True)

    class Meta:
        model = LearningGoal
        fields = (
            "id",
            *EDITABLE_FIELDS,
            "status",
            "progress_percent",
            "completed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("status", "completed_at", "created_at", "updated_at")

    def validate(self, attrs):
        start_date = attrs.get("start_date") or self.instance.start_date
        target_date = attrs.get("target_date") or self.instance.target_date
        try:
            check_dates(start_date, target_date, is_new=self.instance is None)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.message_dict) from error
        return attrs


class StatusActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=list(STATUS_ACTIONS))


class TemplateChoiceSerializer(serializers.Serializer):
    template = serializers.IntegerField(required=False, allow_null=True)


class TopicSerializer(serializers.ModelSerializer):
    # The service checks that these topics belong to the same goal.
    prerequisites = serializers.ListField(
        child=serializers.IntegerField(), required=False, write_only=True, max_length=300
    )

    class Meta:
        model = LearningTopic
        fields = ("id", *TOPIC_FIELDS, "prerequisites", "sequence", "status", "completed_at")
        read_only_fields = ("sequence", "status", "completed_at")

    def to_representation(self, topic):
        data = super().to_representation(topic)
        data["prerequisites"] = [link.requires_id for link in topic.prerequisite_links.all()]
        return data


class TopicStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=LearningTopic.Status.choices)


class TopicMoveSerializer(serializers.Serializer):
    direction = serializers.ChoiceField(choices=["up", "down"])
