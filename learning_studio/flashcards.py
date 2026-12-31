"""Flashcards with growing pauses: a card that is known comes back later each time."""

import datetime
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from django.db import transaction
from django.http import Http404
from django.utils import timezone

from accounts.models import User
from accounts.profile_services import get_profile
from goals.models import LearningTopic
from goals.topic_services import set_status
from progress.models import StudyActivityLog
from progress.services import record_activity

from .models import Flashcard, FlashcardProgress, FlashcardReview
from .selectors import in_best_language

# Days until the next review, by box.
PAUSES = [0, 1, 3, 7, 14, 30]


@dataclass
class CardState:
    card: Flashcard
    progress: FlashcardProgress | None
    is_due: bool


def _today(user):
    return timezone.localdate(timezone=ZoneInfo(get_profile(user).timezone))


def card_states(user, topic):
    """The published cards of a topic: due ones first, those not seen for longest in front."""
    if topic.catalog_topic_id is None:
        return []
    cards = in_best_language(
        Flashcard.objects.filter(topic_id=topic.catalog_topic_id, is_published=True)
    )
    if not cards:
        return []
    progress = {
        item.card_slug: item for item in FlashcardProgress.objects.filter(user=user, topic=topic)
    }
    today = _today(user)
    states = []
    for card in sorted(cards, key=lambda item: (item.sequence, item.slug)):
        found = progress.get(card.slug)
        states.append(CardState(card, found, found is None or found.due_date <= today))
    seen_first = datetime.datetime.min.replace(tzinfo=datetime.UTC)
    states.sort(
        key=lambda state: (
            not state.is_due,
            state.progress.reviewed_at if state.progress else seen_first,
        )
    )
    return states


def next_due_date(states):
    dates = [state.progress.due_date for state in states if state.progress and not state.is_due]
    return min(dates, default=None)


def review_history(user, topic, limit=10):
    return FlashcardReview.objects.filter(
        progress__user=user, progress__topic=topic
    ).select_related("progress")[:limit]


@transaction.atomic
def review_card(user, topic, slug, *, is_known):
    """Save a review. Extra practice before the due date never makes the pause longer."""
    User.objects.select_for_update().get(pk=user.pk)
    state = next((item for item in card_states(user, topic) if item.card.slug == slug), None)
    if state is None:
        raise Http404
    now, today = timezone.now(), _today(user)
    progress = state.progress or FlashcardProgress(user=user, topic=topic, card_slug=slug)
    if is_known:
        progress.known_count += 1
        if state.is_due:
            progress.box = min(progress.box + 1, len(PAUSES) - 1)
            progress.due_date = today + datetime.timedelta(days=PAUSES[progress.box])
    else:
        progress.revision_count += 1
        progress.box = 0
        progress.due_date = today
    progress.reviewed_at = now
    progress.save()
    FlashcardReview.objects.create(progress=progress, is_known=is_known, reviewed_at=now)
    record_activity(
        user,
        kind=StudyActivityLog.Kind.FLASHCARDS,
        event_key=f"cards:{topic.pk}:{today}",
        topic=topic,
    )
    if topic.status == LearningTopic.Status.PENDING:
        set_status(user, topic.goal_id, topic.pk, LearningTopic.Status.IN_PROGRESS)
    return progress
