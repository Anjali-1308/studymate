from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from rest_framework import serializers

from accounts.models import Language, Level, User, UserProfile, Weekday, validate_timezone


def check_password(password, user, field):
    try:
        validate_password(password, user=user)
    except DjangoValidationError as error:
        raise serializers.ValidationError({field: error.messages}) from error


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(trim_whitespace=False, write_only=True)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    is_adult = serializers.BooleanField()

    def validate_is_adult(self, value):
        if not value:
            raise serializers.ValidationError(
                _("StudyMate is only for people who are 18 or older.")
            )
        return value

    def validate(self, attrs):
        details = {
            key: value for key, value in attrs.items() if key not in ("password", "is_adult")
        }
        check_password(attrs["password"], User(**details), "password")
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class EmailSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class LinkSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)


class PasswordResetConfirmSerializer(LinkSerializer):
    new_password = serializers.CharField(trim_whitespace=False, write_only=True)


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "is_email_verified", "is_staff")
        read_only_fields = fields


class StudyDaySerializer(serializers.Serializer):
    weekday = serializers.ChoiceField(choices=Weekday.choices)
    is_active = serializers.BooleanField()
    start_time = serializers.TimeField()

    def validate(self, attrs):
        # A partial profile update may skip study_days, but each day must be complete.
        required = _("This field is required.")
        missing = {name: [required] for name in self.fields if name not in attrs}
        if missing:
            raise serializers.ValidationError(missing)
        return attrs


class ProfileSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, allow_blank=True)
    language = serializers.ChoiceField(choices=Language.choices)
    timezone = serializers.CharField(max_length=64, validators=[validate_timezone])
    level = serializers.ChoiceField(choices=Level.choices)
    daily_minutes = serializers.IntegerField(
        min_value=UserProfile.MIN_DAILY_MINUTES, max_value=UserProfile.MAX_DAILY_MINUTES
    )
    reminder_time = serializers.TimeField(allow_null=True)
    study_days = StudyDaySerializer(many=True)
