"""Reads. Every function takes the user, and another user's goal looks like a missing one."""

from dataclasses import dataclass

from django.db.models import Sum
from django.shortcuts import get_object_or_404

from accounts.profile_services import get_profile

from .models import PROGRESS_TOTALS, LearningGoal, LearningTopic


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
    return goals.annotate(**PROGRESS_TOTALS)


def active_goals(user):
    return goals_for_user(user, LearningGoal.Status.ACTIVE)


def goal_for_user(user, goal_id):
    """The user's own goal, or a 404 response."""
    return get_object_or_404(goals_for_user(user), pk=goal_id)


def daily_load(user):
    """Minutes that active goals need per day, against the limit in the profile."""
    goals = LearningGoal.objects.filter(user=user, status=LearningGoal.Status.ACTIVE)
    planned = goals.aggregate(total=Sum("daily_minutes"))["total"] or 0
    return DailyLoad(planned=planned, limit=get_profile(user).daily_minutes)


def topics_for_goal(user, goal_id):
    return LearningTopic.objects.filter(goal__user=user, goal_id=goal_id).prefetch_related(
        "prerequisite_links__requires"
    )


def topic_for_user(user, goal_id, topic_id):
    """The user's own topic, or a 404 response."""
    return get_object_or_404(topics_for_goal(user, goal_id), pk=topic_id)
