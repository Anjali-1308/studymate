"""Private notes. Every function takes the user, and nobody else can reach a note."""

import datetime

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404

from accounts.models import User
from goals.models import LearningTopic
from progress.services import local_date

from .exceptions import TooManyNotes, UnknownTopic
from .models import UserNote

MAX_NOTES = 2000
# Days until a note comes back. 0 takes it off the list.
REVISION_PAUSES = (1, 7, 30)


def notes_for_user(user, *, search="", topic_id=None):
    notes = UserNote.objects.filter(user=user).select_related("topic__goal")
    if topic_id is not None:
        notes = notes.filter(topic_id=topic_id)
    for word in search.split()[:10]:
        notes = notes.filter(Q(title__icontains=word) | Q(body__icontains=word))
    return notes


def note_for_user(user, note_id):
    """The user's own note, or a 404 response."""
    return get_object_or_404(UserNote.objects.select_related("topic__goal"), user=user, pk=note_id)


def notes_to_revise(user):
    return notes_for_user(user).filter(revise_on__lte=local_date(user)).order_by("revise_on", "id")


def topics_of(user):
    """Topics to which the user may attach a note."""
    return (
        LearningTopic.objects.filter(goal__user=user)
        .select_related("goal")
        .order_by("goal__title", "goal_id", "sequence", "id")
    )


@transaction.atomic
def create_note(user, *, title, body="", topic=None):
    User.objects.select_for_update().get(pk=user.pk)
    if UserNote.objects.filter(user=user).count() >= MAX_NOTES:
        raise TooManyNotes
    _check_topic(user, topic)
    return UserNote.objects.create(user=user, title=title, body=body, topic=topic)


def update_note(user, note_id, **changes):
    note = note_for_user(user, note_id)
    if "topic" in changes:
        _check_topic(user, changes["topic"])
    for name in ("title", "body", "topic"):
        if name in changes:
            setattr(note, name, changes[name])
    note.save()
    return note


def delete_note(user, note_id):
    note_for_user(user, note_id).delete()


def plan_revision(user, note_id, days):
    """Show the note again after some days, or never when days is 0."""
    note = note_for_user(user, note_id)
    note.revise_on = local_date(user) + datetime.timedelta(days=days) if days else None
    note.save(update_fields=["revise_on"])
    return note


def _check_topic(user, topic):
    if topic is not None and topic.goal.user_id != user.pk:
        raise UnknownTopic
