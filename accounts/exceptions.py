from django.utils.translation import gettext_lazy as _


class AccountError(Exception):
    """An expected failure with a message that is safe to show to the user."""

    code = "account_error"
    message = _("Something went wrong. Please try again.")
    status_code = 400

    def __str__(self):
        return str(self.message)


class InvalidCredentials(AccountError):
    code = "invalid_credentials"
    message = _("The email or password is incorrect.")


class EmailNotVerified(AccountError):
    code = "email_not_verified"
    message = _("Verify your email address before logging in.")
    status_code = 403


class TooManyAttempts(AccountError):
    code = "too_many_attempts"
    message = _("Too many attempts. Please wait and try again later.")
    status_code = 429


class NoStudyDay(AccountError):
    code = "no_study_day"
    message = _("Choose at least one study day.")


class InvalidPicture(AccountError):
    code = "invalid_picture"
    message = _("Upload a JPEG, PNG or WebP picture of up to 2 MB.")


class InvalidLink(AccountError):
    code = "invalid_link"
    message = _("This link is invalid or has expired. Please request a new one.")
