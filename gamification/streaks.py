"""Streaks as plain calculations on dates, without a database.

A planned study day without any activity ends a streak. Days on which the learner does not plan
to study never end it, but count when something was done. Today can still be saved.
"""

import datetime

ONE_DAY = datetime.timedelta(days=1)
ONE_WEEK = datetime.timedelta(days=7)
EVERY_DAY = frozenset(range(7))


def daily_streak(days, weekdays, today):
    """Days of the running streak and of the longest one.

    days: dates with activity. weekdays: planned study days, Monday is 0.
    """
    weekdays = weekdays or EVERY_DAY
    days = {day for day in days if day <= today}
    current = longest = 0
    day = min(days, default=today)
    while day <= today:
        if day in days:
            current += 1
            longest = max(longest, current)
        elif day.weekday() in weekdays and day != today:
            current = 0
        day += ONE_DAY
    return current, longest


def weekly_streak(days, today):
    """Weeks in a row with at least one activity: the running streak and the longest one."""
    this_week = _monday(today)
    weeks = {_monday(day) for day in days if day <= today}
    current = longest = 0
    week = min(weeks, default=this_week)
    while week <= this_week:
        if week in weeks:
            current += 1
            longest = max(longest, current)
        elif week != this_week:
            current = 0
        week += ONE_WEEK
    return current, longest


def _monday(day):
    return day - datetime.timedelta(days=day.weekday())
