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


class AnswersMissing(StudioError):
    code = "answers_missing"
    message = _("Answer every question first.")
