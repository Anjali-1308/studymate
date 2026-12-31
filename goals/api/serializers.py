from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from goals.models import LearningGoal
from goals.services import EDITABLE_FIELDS, STATUS_ACTIONS, check_dates


class GoalSerializer(serializers.ModelSerializer):
    class Meta:
        model = LearningGoal
        fields = ("id", *EDITABLE_FIELDS, "status", "completed_at", "created_at", "updated_at")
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
