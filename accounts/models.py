import datetime
import uuid
from functools import lru_cache
from zoneinfo import available_timezones

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


def normalize_email(email):
    """One mailbox, one account: emails are always compared in lower case."""
    return (email or "").strip().lower()


class UserManager(DjangoUserManager):
    use_in_migrations = False

    @classmethod
    def normalize_email(cls, email):
        return normalize_email(email)

    def get_by_natural_key(self, email):
        return self.get(email=normalize_email(email))

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        email = normalize_email(email)
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        # Created from the server's shell, so the address is already trusted.
        extra_fields.setdefault("email_verified_at", timezone.now())
        if extra_fields["is_staff"] is not True or extra_fields["is_superuser"] is not True:
            raise ValueError("A superuser needs is_staff=True and is_superuser=True.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """A learner, or an administrator when is_staff is True."""

    username = None
    email = models.EmailField(_("email address"), unique=True)
    email_verified_at = models.DateTimeField(_("email verified at"), null=True, blank=True)
    # When the person said that they are 18 or older. The AI provider requires it.
    adult_confirmed_at = models.DateTimeField(_("18 or older confirmed at"), null=True, blank=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    def __str__(self):
        return self.email

    @property
    def is_email_verified(self):
        return self.email_verified_at is not None


@lru_cache(maxsize=1)
def known_timezones():
    return frozenset(available_timezones())


def validate_timezone(value):
    if value not in known_timezones():
        raise ValidationError(_("Choose a timezone from the list."), code="invalid_timezone")


def picture_path(instance, filename):
    """A random name: the uploaded file name may be private or unsafe."""
    return f"profile_pictures/{uuid.uuid4().hex}.jpg"


class Level(models.TextChoices):
    BEGINNER = "beginner", _("Beginner")
    INTERMEDIATE = "intermediate", _("Intermediate")
    ADVANCED = "advanced", _("Advanced")


class Language(models.TextChoices):
    ENGLISH = "en", "English"
    HINDI = "hi", "हिन्दी"


class Weekday(models.IntegerChoices):
    """Numbered like datetime.date.weekday()."""

    MONDAY = 0, _("Monday")
    TUESDAY = 1, _("Tuesday")
    WEDNESDAY = 2, _("Wednesday")
    THURSDAY = 3, _("Thursday")
    FRIDAY = 4, _("Friday")
    SATURDAY = 5, _("Saturday")
    SUNDAY = 6, _("Sunday")


class UserProfile(models.Model):
    """Preferences. Use services.get_profile() to read it: older users may have none yet."""

    MIN_DAILY_MINUTES = 15
    MAX_DAILY_MINUTES = 720

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    picture = models.ImageField(upload_to=picture_path, blank=True)
    language = models.CharField(max_length=8, choices=Language.choices, default=Language.ENGLISH)
    timezone = models.CharField(
        max_length=64, default="Asia/Kolkata", validators=[validate_timezone]
    )
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    daily_minutes = models.PositiveSmallIntegerField(
        default=60,
        validators=[MinValueValidator(MIN_DAILY_MINUTES), MaxValueValidator(MAX_DAILY_MINUTES)],
    )
    reminder_time = models.TimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of user {self.user_id}"


class StudyAvailability(models.Model):
    """When a study day starts. Each user has one row per weekday."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="availability"
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField(default=datetime.time(18, 0))
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["weekday"]
        constraints = [
            models.UniqueConstraint(fields=["user", "weekday"], name="one_slot_per_weekday")
        ]

    def __str__(self):
        return f"User {self.user_id}, weekday {self.weekday}"
