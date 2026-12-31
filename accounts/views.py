from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.generic import FormView, TemplateView

from . import services
from .exceptions import AccountError
from .forms import EmailForm, LoginForm, NewPasswordForm, RegistrationForm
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
