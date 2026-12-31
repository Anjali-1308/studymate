from zoneinfo import ZoneInfo

from django.utils import timezone

from accounts.profile_services import get_profile

from .models import StudyActivityLog

Kind = StudyActivityLog.Kind


def record_activity(user, *, kind, event_key, topic=None, minutes=0):
    """Log a finished activity. The same event key is counted only once."""
    entry, _created = StudyActivityLog.objects.get_or_create(
        user=user,
        event_key=event_key,
        defaults={
            "kind": kind,
            "topic": topic,
            "minutes": minutes,
            "local_date": timezone.localdate(timezone=ZoneInfo(get_profile(user).timezone)),
        },
    )
    return entry


def remove_activity(user, event_key):
    """Take back an activity that the learner undid."""
    StudyActivityLog.objects.filter(user=user, event_key=event_key).delete()
