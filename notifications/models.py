from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Kind(models.TextChoices):
    DAILY = "daily", _("Daily study reminder")
    UPCOMING = "upcoming", _("A session starts soon")
    MISSED = "missed", _("Missed sessions")
    REVISION = "revision", _("Revision for today")
    DEADLINE = "deadline", _("A goal ends soon")
    QUIZ = "quiz", _("Quiz suggestions")


class Notification(models.Model):
    """One message. The text is made when it is shown, in the language chosen at that time."""

    class EmailState(models.TextChoices):
        NONE = "none", "No email"
        PENDING = "pending", "Waiting"
        SENDING = "sending", "Being sent"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    # The values for the text, such as the name of the topic.
    data = models.JSONField(default=dict, blank=True)
    # A page of this site.
    path = models.CharField(max_length=300)
    # Names the event, so that it is announced only once.
    event_key = models.CharField(max_length=120)
    in_app = models.BooleanField(default=True)
    read_at = models.DateTimeField(null=True, blank=True)
    email_state = models.CharField(
        max_length=20, choices=EmailState.choices, default=EmailState.NONE
    )
    email_attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "in_app", "read_at"], name="unread_notifications"),
            models.Index(fields=["email_state", "created_at"], name="waiting_emails"),
        ]
        constraints = [models.UniqueConstraint(fields=["user", "event_key"], name="announced_once")]

    def __str__(self):
        return f"{self.kind} for user {self.user_id}"


class NotificationPreference(models.Model):
    """The choice for one kind. Without a row the defaults apply."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preferences"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    in_app = models.BooleanField(default=True)
    email = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["user", "kind"], name="one_choice_per_kind")]

    def __str__(self):
        return f"{self.kind} for user {self.user_id}"
