"""The words of every notification, in the active language."""

import datetime

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from .models import Kind


def render(notification):
    """The title and the text."""
    data = notification.data
    kind = notification.kind
    if kind == Kind.DAILY:
        if data["sessions"]:
            text = _("Sessions planned for today: %(sessions)s.") % data
        else:
            text = _("Even 15 minutes help you to keep going.")
        return _("Time to study"), text
    if kind == Kind.UPCOMING:
        text = _("%(topic)s starts at %(time)s.") % data
        return _("Your next session starts soon"), text
    if kind == Kind.MISSED:
        text = _("Missed sessions today: %(sessions)s. You can choose new times for them.") % data
        return _("You missed something today"), text
    if kind == Kind.REVISION:
        text = _("Flashcards: %(cards)s. Notes: %(notes)s.") % data
        return _("Time for a short revision"), text
    if kind == Kind.DEADLINE:
        date = datetime.date.fromisoformat(data["date"])
        text = _("%(goal)s: the target date is %(date)s.") % {
            "goal": data["goal"],
            "date": date_format(date, "j F Y"),
        }
        return _("Your goal ends soon"), text
    text = _("The last quiz about %(topic)s was difficult. Would you like to try again?") % data
    return _("A quiz worth repeating"), text
