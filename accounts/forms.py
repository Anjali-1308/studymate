from django import forms
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm
from django.contrib.auth.password_validation import (
    password_validators_help_text_html,
    validate_password,
)
from django.core.exceptions import ValidationError
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from . import services
from .exceptions import AccountError
from .models import Language, Level, User, UserProfile, known_timezones, normalize_email


class BootstrapFormMixin:
    """Adds Bootstrap classes, including the error state."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = "form-control"
            if isinstance(field.widget, forms.Select):
                css = "form-select"
            elif isinstance(field.widget, forms.CheckboxInput):
                css = "form-check-input ms-2"
            field.widget.attrs["class"] = css

    def full_clean(self):
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                self.fields[name].widget.attrs["class"] += " is-invalid"


class RegistrationForm(BootstrapFormMixin, forms.Form):
    first_name = forms.CharField(
        label=_("First name"),
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "given-name", "autofocus": True}),
    )
    last_name = forms.CharField(
        label=_("Last name (optional)"),
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"autocomplete": "family-name"}),
    )
    email = forms.EmailField(
        label=_("Email"),
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    password1 = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=password_validators_help_text_html(),
    )
    password2 = forms.CharField(
        label=_("Confirm password"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    is_adult = forms.BooleanField(
        label=_("I am 18 years old or older"),
        error_messages={"required": _("StudyMate is only for people who are 18 or older.")},
    )

    def clean_email(self):
        return normalize_email(self.cleaned_data["email"])

    def clean(self):
        data = super().clean()
        password = data.get("password1")
        if password and data.get("password2") and password != data["password2"]:
            self.add_error("password2", _("The two passwords do not match."))
        elif password:
            user = User(
                email=data.get("email", ""),
                first_name=data.get("first_name", ""),
                last_name=data.get("last_name", ""),
            )
            try:
                validate_password(password, user=user)
            except ValidationError as error:
                self.add_error("password1", error)
        return data


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    # Django's login view expects the field to be called "username".
    username = forms.EmailField(
        label=_("Email"),
        widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}),
    )

    def clean(self):
        email = self.cleaned_data.get("username")
        password = self.cleaned_data.get("password")
        if email and password:
            try:
                user = services.authenticate_user(self.request, email=email, password=password)
            except AccountError as error:
                raise ValidationError(str(error), code=error.code) from error
            self.confirm_login_allowed(user)
            self.user_cache = user
        return self.cleaned_data


class AdminLoginForm(LoginForm):
    """The admin site uses the same limits and verification rule, plus is_staff."""

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError(_("This account cannot open the admin site."), code="not_staff")


class EmailForm(BootstrapFormMixin, forms.Form):
    email = forms.EmailField(
        label=_("Email"),
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}),
    )


class NewPasswordForm(BootstrapFormMixin, SetPasswordForm):
    def save(self, commit=True):
        services.reset_password(self.user, self.cleaned_data["new_password1"])
        return self.user


def timezone_choices():
    """Region names such as Asia/Kolkata, without technical aliases."""
    names = (name for name in known_timezones() if "/" in name and not name.startswith("Etc/"))
    return [("UTC", "UTC"), *((name, name.replace("_", " ")) for name in sorted(names))]


class ProfileForm(BootstrapFormMixin, forms.Form):
    first_name = forms.CharField(
        label=_("First name"),
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "given-name"}),
    )
    last_name = forms.CharField(
        label=_("Last name (optional)"),
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"autocomplete": "family-name"}),
    )
    language = forms.ChoiceField(label=_("Language"), choices=Language.choices)
    timezone = forms.ChoiceField(label=_("Timezone"), choices=timezone_choices)
    level = forms.ChoiceField(label=_("Learning level"), choices=Level.choices)
    daily_minutes = forms.IntegerField(
        label=_("Study time per day (minutes)"),
        min_value=UserProfile.MIN_DAILY_MINUTES,
        max_value=UserProfile.MAX_DAILY_MINUTES,
        help_text=_("The most you want to study in a day, for all goals together."),
    )
    reminder_time = forms.TimeField(
        label=_("Reminder time (optional)"),
        required=False,
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
    )


class StudyDaysForm(forms.Form):
    """One checkbox and one start time for each weekday."""

    def __init__(self, *args, availability, **kwargs):
        super().__init__(*args, **kwargs)
        self.weekdays = []
        for slot in availability:
            day = slot.get_weekday_display()
            self.weekdays.append(slot.weekday)
            self.fields[f"active_{slot.weekday}"] = forms.BooleanField(
                label=day,
                required=False,
                initial=slot.is_active,
                widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
            )
            self.fields[f"start_{slot.weekday}"] = forms.TimeField(
                label=gettext("Start time on %(day)s") % {"day": day},
                initial=slot.start_time,
                widget=forms.TimeInput(
                    format="%H:%M", attrs={"type": "time", "class": "form-control"}
                ),
            )

    def rows(self):
        return [(self[f"active_{day}"], self[f"start_{day}"]) for day in self.weekdays]

    def study_days(self):
        data = self.cleaned_data
        return {day: (data[f"active_{day}"], data[f"start_{day}"]) for day in self.weekdays}


class PictureForm(BootstrapFormMixin, forms.Form):
    # The service checks the contents, so the web page and any later API agree.
    picture = forms.FileField(
        label=_("Choose a picture"),
        widget=forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        help_text=_("JPEG, PNG or WebP, up to 2 MB. Only you can see it."),
    )
