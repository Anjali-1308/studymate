from django.db import transaction
from django.db.models import Sum

from progress.services import local_date

from .models import Achievement, PointTransaction, UserAchievement
from .selectors import metrics_for_user

Reason = PointTransaction.Reason

POINTS = {
    Reason.LESSON: 20,
    Reason.QUIZ: 30,
    Reason.FLASHCARDS: 5,
    Reason.EXERCISE: 5,
    Reason.TOPIC: 50,
}
SESSION_POINTS = 5
SESSION_MINUTES = 15
SESSION_POINTS_PER_DAY = 40


def topic_key(topic, part=""):
    """The same for a shared topic in every goal, so adding it again gives no new points."""
    name = f"catalog-{topic.catalog_topic_id}" if topic.catalog_topic_id else f"own-{topic.pk}"
    return f"{name}:{part}" if part else name


@transaction.atomic
def award(user, reason, key):
    """Give the points for something that was done for the first time."""
    _pay(user, reason, key, POINTS[reason])
    check_achievements(user)


@transaction.atomic
def award_session(user, session_id, minutes):
    """Points for every full 15 minutes, up to a limit per day."""
    today = local_date(user)
    earned = PointTransaction.objects.filter(
        user=user, reason=Reason.SESSION, local_date=today
    ).aggregate(total=Sum("points"))["total"]
    points = min(
        SESSION_POINTS * (minutes // SESSION_MINUTES), SESSION_POINTS_PER_DAY - (earned or 0)
    )
    if points > 0:
        _pay(user, Reason.SESSION, session_id, points)
    check_achievements(user)


def revoke_session(user, session_id):
    """The learner took a finished session back. Badges stay."""
    PointTransaction.objects.filter(user=user, event_key=f"session:{session_id}").delete()


def check_achievements(user):
    """Save the badges that were reached now, and return them."""
    missing = list(Achievement.objects.filter(is_active=True).exclude(user_achievements__user=user))
    if not missing:
        return []
    metrics = metrics_for_user(user)
    reached = [item for item in missing if metrics[item.metric] >= item.threshold]
    for achievement in reached:
        UserAchievement.objects.get_or_create(user=user, achievement=achievement)
    return reached


def _pay(user, reason, key, points):
    PointTransaction.objects.get_or_create(
        user=user,
        event_key=f"{reason.value}:{key}",
        defaults={"reason": reason, "points": points, "local_date": local_date(user)},
    )
