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


class DuplicateTopic(GoalError):
    code = "duplicate_topic"
    message = _("This goal already has a topic with this title.")


class TooManyTopics(GoalError):
    code = "too_many_topics"
    message = _("A goal can have at most 300 topics.")


class InvalidPrerequisite(GoalError):
    code = "invalid_prerequisite"
    message = _("Choose topics from the same goal.")
    status_code = 400


class CircularPrerequisite(GoalError):
    code = "circular_prerequisite"
    message = _("These topics would wait for each other. Remove one of them.")
    status_code = 400
