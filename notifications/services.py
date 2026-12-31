import datetime
import logging

from django.conf import settings
from django.core import signing
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import F
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import override

from accounts.models import User
from accounts.profile_services import get_profile

from .models import Kind, Notification, NotificationPreference
from .rules import events_for_user, users_with_reminders
from .texts import render

logger = logging.getLogger(__name__)

EmailState = Notification.EmailState

# Only what the learner asked for by setting a time or a target date is sent by email at first.
EMAIL_BY_DEFAULT = {Kind.DAILY, Kind.DEADLINE}
MAX_ATTEMPTS = 3
EMAIL_EXPIRES = datetime.timedelta(hours=3)
KEEP_FOR = datetime.timedelta(days=90)
SIGNATURE = "notifications.email-off"


# --- Preferences ----------------------------------------------------------------------


def preferences_for_user(user):
    """One entry for every kind, saved or with the defaults."""
    saved = {item.kind: item for item in user.notification_preferences.all()}
    return [
        saved.get(kind.value)
        or NotificationPreference(user=user, kind=kind.value, email=kind in EMAIL_BY_DEFAULT)
        for kind in Kind
    ]


@transaction.atomic
def set_preferences(user, choices):
    """choices maps a kind to (in_app, email). Other kinds stay as they are."""
    for kind, (in_app, email) in choices.items():
        NotificationPreference.objects.update_or_create(
            user=user, kind=kind, defaults={"in_app": in_app, "email": email}
        )


def email_off_token(user):
    return signing.dumps(user.pk, salt=SIGNATURE)


def user_from_token(token):
    """The user of an unsubscribe link, or None when the link was changed."""
    try:
        return User.objects.filter(pk=signing.loads(token, salt=SIGNATURE)).first()
    except signing.BadSignature:
        return None


def turn_email_off(user):
    choices = {item.kind: (item.in_app, False) for item in preferences_for_user(user)}
    set_preferences(user, choices)
    Notification.objects.filter(user=user, email_state=EmailState.PENDING).update(
        email_state=EmailState.NONE
    )


# --- Reading --------------------------------------------------------------------------


def notifications_for_user(user):
    return Notification.objects.filter(user=user, in_app=True)


def unread_count(user):
    return notifications_for_user(user).filter(read_at=None).count()


def mark_read(user, notification_id=None):
    """Mark one notification as read, or all of them."""
    unread = notifications_for_user(user).filter(read_at=None)
    if notification_id is not None:
        unread = unread.filter(pk=notification_id)
    return unread.update(read_at=timezone.now())


# --- Creating and sending -------------------------------------------------------------


def create_notifications(user):
    """Save what should be announced now. Returns the number of new notifications."""
    choices = {item.kind: item for item in preferences_for_user(user)}
    created = 0
    for event in events_for_user(user):
        choice = choices[event.kind]
        by_email = choice.email and user.is_email_verified
        if not choice.in_app and not by_email:
            continue
        _notification, is_new = Notification.objects.get_or_create(
            user=user,
            event_key=f"{event.kind}:{event.key}",
            defaults={
                "kind": event.kind,
                "data": event.data,
                "path": event.path,
                "in_app": choice.in_app,
                "email_state": EmailState.PENDING if by_email else EmailState.NONE,
            },
        )
        created += is_new
    return created


def create_for_everyone():
    """One learner with a problem must not keep the others from getting their reminders."""
    created = 0
    users = users_with_reminders().filter(is_active=True, email_verified_at__isnull=False)
    for user in users.select_related("profile").iterator(chunk_size=500):
        try:
            created += create_notifications(user)
        except Exception:
            logger.exception("Could not create the reminders of user %s", user.pk)
    return created


def send_emails():
    """Send the waiting emails, one for each learner. Returns the number of emails sent."""
    waiting = Notification.objects.filter(email_state=EmailState.PENDING)
    waiting.filter(created_at__lt=timezone.now() - EMAIL_EXPIRES).update(
        email_state=EmailState.FAILED
    )
    user_ids = waiting.order_by("user_id").values_list("user_id", flat=True).distinct()
    sent = 0
    for user in User.objects.filter(pk__in=list(user_ids), is_active=True):
        sent += _send_to(user)
    return sent


def _send_to(user):
    claimed = []
    for notification in user.notifications.filter(email_state=EmailState.PENDING):
        # Only one process can change the state, so nobody gets the same email twice.
        if Notification.objects.filter(pk=notification.pk, email_state=EmailState.PENDING).update(
            email_state=EmailState.SENDING, email_attempts=F("email_attempts") + 1
        ):
            claimed.append(notification)
    if not claimed:
        return 0
    rows = Notification.objects.filter(pk__in=[item.pk for item in claimed])
    try:
        _build_email(user, claimed).send()
    except Exception:
        logger.exception("Could not send the reminders of user %s", user.pk)
        rows.filter(email_attempts__gte=MAX_ATTEMPTS).update(email_state=EmailState.FAILED)
        rows.filter(email_attempts__lt=MAX_ATTEMPTS).update(email_state=EmailState.PENDING)
        return 0
    rows.update(email_state=EmailState.SENT)
    return 1


def _build_email(user, notifications):
    off_url = settings.SITE_URL + reverse("notifications:email_off", args=[email_off_token(user)])
    with override(get_profile(user).language):
        items = []
        for notification in notifications:
            title, text = render(notification)
            items.append(
                {"title": title, "text": text, "url": settings.SITE_URL + notification.path}
            )
        subject = items[0]["title"] if len(items) == 1 else _("Your reminders for today")
        body = render_to_string(
            "notifications/emails/reminder.txt", {"user": user, "items": items, "off_url": off_url}
        )
    return EmailMessage(
        subject=" ".join(subject.split()),
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
        headers={"List-Unsubscribe": f"<{off_url}>"},
    )


def delete_old():
    """Notifications are no archive."""
    deleted, _details = Notification.objects.filter(
        created_at__lt=timezone.now() - KEEP_FOR
    ).delete()
    return deleted
