"""Goal business rules, shared by the web pages and the API."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import User
from syllabus.selectors import subject_named

from .exceptions import DuplicateGoal, InvalidStatusChange
from .models import LearningGoal
from .selectors import goal_for_user, goals_for_user
from .topic_services import apply_template

Status = LearningGoal.Status

EDITABLE_FIELDS = (
    "title",
    "description",
    "subject",
    "level",
    "start_date",
    "target_date",
    "daily_minutes",
    "planning_mode",
)

# action: (statuses it can start from, resulting status)
STATUS_ACTIONS = {
    "pause": ({Status.ACTIVE}, Status.PAUSED),
    "resume": ({Status.PAUSED}, Status.ACTIVE),
    "complete": ({Status.ACTIVE, Status.PAUSED}, Status.COMPLETED),
    "reopen": ({Status.COMPLETED}, Status.ACTIVE),
}


def check_dates(start_date, target_date, *, is_new):
    """Raise a ValidationError for the target date. Today is in the user's timezone."""
    if target_date < start_date:
        raise ValidationError(
            {"target_date": _("The target date cannot be before the start date.")}
        )
    if is_new and target_date < timezone.localdate():
        raise ValidationError({"target_date": _("The target date cannot be in the past.")})


@transaction.atomic
def create_goal(user, data, *, template=None):
    """Create the goal and, with a syllabus template, all of its topics."""
    _lock(user)
    goal = LearningGoal(user=user, **_editable(data))
    check_dates(goal.start_date, goal.target_date, is_new=True)
    _check_duplicate(goal)
    goal.catalog_subject = template.subject if template else subject_named(goal.subject)
    goal.save()
    if template:
        apply_template(user, goal.pk, template)
        goal.refresh_from_db()
    return goal


@transaction.atomic
def update_goal(user, goal_id, data):
    _lock(user)
    goal = goal_for_user(user, goal_id)
    for field, value in _editable(data).items():
        setattr(goal, field, value)
    check_dates(goal.start_date, goal.target_date, is_new=False)
    _check_duplicate(goal)
    if "subject" in data:
        goal.catalog_subject = subject_named(goal.subject)
    goal.save()
    return goal


@transaction.atomic
def change_status(user, goal_id, action):
    """Pause, resume, complete or reopen. Repeating the same action changes nothing."""
    if action not in STATUS_ACTIONS:
        raise InvalidStatusChange
    _lock(user)
    goal = goal_for_user(user, goal_id)
    allowed_from, new_status = STATUS_ACTIONS[action]
    if goal.status == new_status:
        return goal
    if goal.status not in allowed_from:
        raise InvalidStatusChange
    goal.status = new_status
    goal.completed_at = timezone.now() if new_status == Status.COMPLETED else None
    _check_duplicate(goal)
    goal.save()
    return goal


def delete_goal(user, goal_id):
    goal_for_user(user, goal_id).delete()


def _lock(user):
    """One goal change at a time per user, so a double click cannot create two goals."""
    User.objects.select_for_update().get(pk=user.pk)


def _editable(data):
    return {field: data[field] for field in EDITABLE_FIELDS if field in data}


def _check_duplicate(goal):
    if goal.status == Status.COMPLETED:
        return
    others = goals_for_user(goal.user).exclude(pk=goal.pk).exclude(status=Status.COMPLETED)
    if others.filter(title__iexact=goal.title).exists():
        raise DuplicateGoal
