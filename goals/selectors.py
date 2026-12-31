"""Reads. Every function takes the user, and another user's goal looks like a missing one."""

from dataclasses import dataclass

from django.db.models import Sum
from django.shortcuts import get_object_or_404

from accounts.profile_services import get_profile

from .models import LearningGoal


@dataclass(frozen=True)
class DailyLoad:
    planned: int
    limit: int

    @property
    def is_exceeded(self):
        return self.planned > self.limit


def goals_for_user(user, status=None):
    goals = LearningGoal.objects.filter(user=user)
    if status in LearningGoal.Status.values:
        goals = goals.filter(status=status)
    return goals


def active_goals(user):
    return goals_for_user(user, LearningGoal.Status.ACTIVE)


def goal_for_user(user, goal_id):
    """The user's own goal, or a 404 response."""
    return get_object_or_404(goals_for_user(user), pk=goal_id)


def daily_load(user):
    """Minutes that active goals need per day, against the limit in the profile."""
    planned = active_goals(user).aggregate(total=Sum("daily_minutes"))["total"] or 0
    return DailyLoad(planned=planned, limit=get_profile(user).daily_minutes)
