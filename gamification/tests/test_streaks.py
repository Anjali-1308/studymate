import datetime
import unittest

from gamification.streaks import daily_streak, weekly_streak

# A Wednesday.
TODAY = datetime.date(2027, 1, 6)
ALL = set(range(7))


def ago(*numbers):
    return {TODAY - datetime.timedelta(days=number) for number in numbers}


class DailyStreakTests(unittest.TestCase):
    def test_cases(self):
        for name, days, weekdays, expected in (
            ("nothing yet", ago(), ALL, (0, 0)),
            ("only today", ago(0), ALL, (1, 1)),
            ("today can still be saved", ago(1, 2, 3), ALL, (3, 3)),
            ("a missed day ends it", ago(0, 2, 3, 4), ALL, (1, 3)),
            ("yesterday was missed", ago(2, 3), ALL, (0, 2)),
            # Saturday and Sunday are 4 and 3 days ago.
            ("free weekend", ago(0, 1, 2, 5, 6), {0, 1, 2, 3, 4}, (5, 5)),
            ("extra work at the weekend", ago(0, 1, 2, 3, 5), {0, 1, 2, 3, 4}, (5, 5)),
            ("no planned days at all", ago(0, 2), set(), (1, 1)),
            ("a date in the future", {TODAY + datetime.timedelta(days=1)}, ALL, (0, 0)),
        ):
            with self.subTest(name):
                self.assertEqual(daily_streak(days, weekdays, TODAY), expected)


class WeeklyStreakTests(unittest.TestCase):
    def test_cases(self):
        for name, days, expected in (
            ("nothing yet", ago(), (0, 0)),
            ("this week", ago(0, 1), (1, 1)),
            ("this week can still be saved", ago(3, 10), (2, 2)),
            ("a week without anything ends it", ago(0, 14, 21), (1, 2)),
        ):
            with self.subTest(name):
                self.assertEqual(weekly_streak(days, TODAY), expected)
