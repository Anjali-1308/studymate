from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.utils.translation import override
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.views.generic import FormView, TemplateView, View
from django.views.i18n import set_language as django_set_language

from . import profile_services, services
from .exceptions import AccountError
from .forms import (
    EmailForm,
    LoginForm,
    NewPasswordForm,
    PictureForm,
    ProfileForm,
    RegistrationForm,
    StudyDaysForm,
)
from .throttling import client_ip


class AccountServiceFormView(FormView):
    """Runs one service with the cleaned form and shows its error on the form."""

    def run_service(self, data):
        raise NotImplementedError

    def form_valid(self, form):
        try:
            self.run_service(form.cleaned_data)
        except AccountError as error:
            form.add_error(None, str(error))
            return self.form_invalid(form)
        return super().form_valid(form)


class RegisterView(AccountServiceFormView):
    template_name = "accounts/register.html"
    form_class = RegistrationForm
    success_url = reverse_lazy("accounts:check_email")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard:home")
        return super().dispatch(request, *args, **kwargs)

    def run_service(self, data):
        services.register_user(
            email=data["email"],
            password=data["password1"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            ip=client_ip(self.request),
        )


class CheckEmailView(TemplateView):
    template_name = "accounts/check_email.html"


class ResendVerificationView(AccountServiceFormView):
    template_name = "accounts/resend_verification.html"
    form_class = EmailForm
    success_url = reverse_lazy("accounts:check_email")

    def run_service(self, data):
        services.resend_verification(email=data["email"], ip=client_ip(self.request))


@method_decorator(never_cache, name="dispatch")
class VerifyEmailView(TemplateView):
    """GET shows a button and POST verifies, so mail scanners cannot use up the link."""

    template_name = "accounts/verify_email.html"

    def post(self, request, uidb64, token):
        try:
            services.verify_email(uid=uidb64, token=token)
        except AccountError as error:
            messages.error(request, str(error))
            return redirect("accounts:resend_verification")
        messages.success(request, _("Your email is verified. You can log in now."))
        return redirect("accounts:login")


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class PasswordResetRequestView(AccountServiceFormView):
    template_name = "accounts/password_reset.html"
    form_class = EmailForm
    success_url = reverse_lazy("accounts:password_reset_sent")

    def run_service(self, data):
        services.request_password_reset(email=data["email"], ip=client_ip(self.request))


class PasswordResetSentView(TemplateView):
    template_name = "accounts/password_reset_sent.html"


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    form_class = NewPasswordForm
    success_url = reverse_lazy("accounts:login")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, _("Your password is changed. You can log in now."))
        return response


@require_POST
def set_language(request):
    """Remember the language in a cookie, and in the profile of a logged-in user."""
    language = request.POST.get("language")
    if request.user.is_authenticated and language in dict(settings.LANGUAGES):
        profile_services.set_language(request.user, language)
    return django_set_language(request)


class ProfileView(LoginRequiredMixin, View):
    def get(self, request):
        return self.show(request, *self.forms(request))

    def post(self, request):
        profile_form, days_form = self.forms(request, request.POST)
        # Validate both, so all errors appear at once.
        if all([profile_form.is_valid(), days_form.is_valid()]):
            try:
                profile = profile_services.update_profile(
                    request.user,
                    data=profile_form.cleaned_data,
                    study_days=days_form.study_days(),
                )
            except AccountError as error:
                days_form.add_error(None, str(error))
            else:
                with override(profile.language):
                    messages.success(request, _("Your profile is saved."))
                return redirect("accounts:profile")
        return self.show(request, profile_form, days_form)

    def forms(self, request, data=None):
        user = request.user
        profile = profile_services.get_profile(user)
        initial = {
            "first_name": user.first_name,
            "last_name": user.last_name,
            "language": profile.language,
            "timezone": profile.timezone,
            "level": profile.level,
            "daily_minutes": profile.daily_minutes,
            "reminder_time": profile.reminder_time,
        }
        return (
            ProfileForm(data, initial=initial),
            StudyDaysForm(data, availability=profile_services.get_availability(user)),
        )

    def show(self, request, profile_form, days_form):
        return render(
            request,
            "accounts/profile.html",
            {
                "form": profile_form,
                "days_form": days_form,
                "picture_form": PictureForm(),
                "profile": profile_services.get_profile(request.user),
            },
        )


@method_decorator(never_cache, name="dispatch")
class PictureView(LoginRequiredMixin, View):
    """Pictures are private: the file is always the logged-in user's own."""

    def get(self, request):
        profile = profile_services.get_profile(request.user)
        if not profile.picture:
            raise Http404
        try:
            picture = profile.picture.open("rb")
        except FileNotFoundError as error:
            raise Http404 from error
        return FileResponse(picture, content_type="image/jpeg")

    def post(self, request):
        form = PictureForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, " ".join(form.errors.get("picture", [])))
            return redirect("accounts:profile")
        try:
            profile_services.set_picture(request.user, form.cleaned_data["picture"])
        except AccountError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, _("Your picture is saved."))
        return redirect("accounts:profile")


class PictureDeleteView(LoginRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request):
        profile_services.delete_picture(request.user)
        messages.success(request, _("Your picture is removed."))
        return redirect("accounts:profile")
