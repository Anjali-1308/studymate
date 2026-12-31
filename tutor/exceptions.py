from django.utils.translation import gettext_lazy as _


class TutorError(Exception):
    """An expected failure with a message that is safe to show to the user."""

    message = _("Something went wrong. Please try again.")

    def __str__(self):
        return str(self.message)


class NothingAsked(TutorError):
    message = _("Write or say what you want to learn.")


class NotConnected(TutorError):
    message = _("The AI teacher is not connected yet, so new courses and notes cannot be made.")


class KeyRefused(TutorError):
    message = _("The AI teacher refused the key. The administrator has to check it.")


class Busy(TutorError):
    message = _("The AI teacher has reached its free limit for now. Please try again later.")


class NoAnswer(TutorError):
    message = _("The AI teacher did not answer properly. Please try again.")


class DailyLimit(TutorError):
    message = _("You have reached today's limit for new AI notes. Saved notes still open.")


class CannotTeach(TutorError):
    message = _("I cannot make a course for this. Try the name of a subject, skill or exam.")
