from django.utils.translation import gettext_lazy as _


class PlannerError(Exception):
    """An expected failure with a message that is safe to show to the user."""

    code = "planner_error"
    message = _("Something went wrong. Please try again.")
    status_code = 409

    def __str__(self):
        return str(self.message)


class NothingToPlan(PlannerError):
    code = "nothing_to_plan"
    message = _("There is nothing to plan yet. Add topics to an active goal first.")


class SessionOverlap(PlannerError):
    code = "session_overlap"
    message = _("You already have a session at this time.")


class SessionInPast(PlannerError):
    code = "session_in_past"
    message = _("Choose a time in the future.")
    status_code = 400


class SessionPastMidnight(PlannerError):
    code = "session_past_midnight"
    message = _("A session must end before midnight.")
    status_code = 400


class SessionCompleted(PlannerError):
    code = "session_completed"
    message = _("A completed session cannot be changed.")


class TopicNotActive(PlannerError):
    code = "topic_not_active"
    message = _("Choose a topic from an active goal.")
    status_code = 400
