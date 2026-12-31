from django.utils.translation import gettext_lazy as _


class GoalError(Exception):
    """An expected failure with a message that is safe to show to the user."""

    code = "goal_error"
    message = _("Something went wrong. Please try again.")
    status_code = 409

    def __str__(self):
        return str(self.message)


class DuplicateGoal(GoalError):
    code = "duplicate_goal"
    message = _("You already have an unfinished goal with this title.")


class InvalidStatusChange(GoalError):
    code = "invalid_status_change"
    message = _("This change is not possible for the goal's current status.")
