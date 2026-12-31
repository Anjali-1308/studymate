import datetime
from dataclasses import dataclass

from django.db.models import Count, Sum
from django.utils import timezone

from accounts.profile_services import get_availability
from progress.models import StudyActivityLog
from progress.services import local_date

from .models import Achievement, PointTransaction, UserAchievement
from .streaks import daily_streak, weekly_streak

Metric = Achievement.Metric


@dataclass(frozen=True)
class Streaks:
    daily: int
    longest_daily: int
    weekly: int
    longest_weekly: int


@dataclass(frozen=True)
class Badge:
    achievement: Achievement
    value: int
    earned_at: datetime.datetime | None

    @property
    def percent(self):
        return min(100, 100 * self.value // max(1, self.achievement.threshold))

    @property
    def is_new(self):
        day = datetime.timedelta(days=1)
        return self.earned_at is not None and timezone.now() - self.earned_at < day


def streaks_for_user(user):
    log = StudyActivityLog.objects.filter(user=user).order_by()
    days = set(log.values_list("local_date", flat=True).distinct())
    weekdays = {slot.weekday for slot in get_availability(user) if slot.is_active}
    today = local_date(user)
    daily, longest_daily = daily_streak(days, weekdays, today)
    weekly, longest_weekly = weekly_streak(days, today)
    return Streaks(daily, longest_daily, weekly, longest_weekly)


def total_points(user):
    transactions = PointTransaction.objects.filter(user=user)
    return transactions.aggregate(total=Sum("points"))["total"] or 0


def study_minutes(user):
    log = StudyActivityLog.objects.filter(user=user)
    return log.aggregate(total=Sum("minutes"))["total"] or 0


def metrics_for_user(user):
    """The value of every metric a badge can ask for."""
    transactions = PointTransaction.objects.filter(user=user).order_by()
    counts = dict(transactions.values_list("reason").annotate(number=Count("id")))
    streaks = streaks_for_user(user)
    return {
        Metric.POINTS: total_points(user),
        Metric.LESSONS: counts.get("lesson", 0),
        Metric.QUIZZES: counts.get("quiz", 0),
        Metric.EXERCISES: counts.get("exercise", 0),
        Metric.TOPICS: counts.get("topic", 0),
        Metric.HOURS: study_minutes(user) // 60,
        Metric.DAILY_STREAK: streaks.longest_daily,
        Metric.WEEKLY_STREAK: streaks.longest_weekly,
    }


def badges_for_user(user):
    """All badges: the earned ones first, the newest in front, then those closest to the goal."""
    earned = dict(
        UserAchievement.objects.filter(user=user).values_list("achievement_id", "earned_at")
    )
    metrics = metrics_for_user(user)
    badges = [
        Badge(item, metrics[item.metric], earned.get(item.pk))
        for item in Achievement.objects.all()
        if item.is_active or item.pk in earned
    ]
    have = sorted((b for b in badges if b.earned_at), key=lambda b: b.earned_at, reverse=True)
    open_badges = sorted((b for b in badges if not b.earned_at), key=lambda b: -b.percent)
    return have + open_badges
