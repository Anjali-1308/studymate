from django.utils.translation import gettext_lazy as _


class StudioError(Exception):
    """An expected failure with a message that is safe to show to the user."""

    code = "studio_error"
    message = _("Something went wrong. Please try again.")
    status_code = 400

    def __str__(self):
        return str(self.message)


class NoQuestions(StudioError):
    code = "no_questions"
    message = _("There are no quiz questions of this level yet.")


class ChooseAnAnswer(StudioError):
    code = "choose_an_answer"
    message = _("Choose an answer.")


class NoExercises(StudioError):
    code = "no_exercises"
    message = _("There are no exercises for this game yet.")


class AnswerIncomplete(StudioError):
    code = "answer_incomplete"
    message = _("Your answer is not complete. Fill in everything, and use each place only once.")


class TooManyNotes(StudioError):
    code = "too_many_notes"
    message = _("You have reached the limit for notes. Delete some old ones first.")


class UnknownTopic(StudioError):
    code = "unknown_topic"
    message = _("Choose one of your own topics.")


class TooManyReports(StudioError):
    code = "too_many_reports"
    message = _("You have sent many reports today. Please try again tomorrow.")
    status_code = 429


class AnswersMissing(StudioError):
    code = "answers_missing"
    message = _("Answer every question first.")
