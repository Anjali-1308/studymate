from django.contrib.auth import login, logout
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import profile_services, services
from accounts.exceptions import AccountError
from accounts.throttling import client_ip

from .serializers import (
    EmailSerializer,
    LinkSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    ProfileSerializer,
    RegisterSerializer,
    UserSerializer,
    check_password,
)


# DRF checks CSRF only for logged-in users, so anonymous endpoints add the check here.
@method_decorator(csrf_protect, name="dispatch")
class PublicAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = None

    def validated(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def handle_exception(self, exc):
        if isinstance(exc, AccountError):
            return Response({"code": exc.code, "detail": str(exc)}, status=exc.status_code)
        return super().handle_exception(exc)


class CsrfView(PublicAPIView):
    """Sets the CSRF cookie and returns the token for the X-CSRFToken header."""

    def get(self, request):
        return Response({"csrf_token": get_token(request._request)})


class RegisterView(PublicAPIView):
    serializer_class = RegisterSerializer

    def post(self, request):
        services.register_user(**self.validated(request), ip=client_ip(request))
        return Response(
            {"detail": _("Check your email to continue.")}, status=status.HTTP_202_ACCEPTED
        )


class ResendVerificationView(PublicAPIView):
    serializer_class = EmailSerializer

    def post(self, request):
        services.resend_verification(**self.validated(request), ip=client_ip(request))
        return Response(
            {"detail": _("Check your email to continue.")}, status=status.HTTP_202_ACCEPTED
        )


class VerifyEmailView(PublicAPIView):
    serializer_class = LinkSerializer

    def post(self, request):
        services.verify_email(**self.validated(request))
        return Response({"detail": _("Your email is verified. You can log in now.")})


class LoginView(PublicAPIView):
    serializer_class = LoginSerializer

    def post(self, request):
        user = services.authenticate_user(request._request, **self.validated(request))
        login(request._request, user)
        return Response(UserSerializer(user).data)


class PasswordResetView(PublicAPIView):
    serializer_class = EmailSerializer

    def post(self, request):
        services.request_password_reset(**self.validated(request), ip=client_ip(request))
        return Response(
            {"detail": _("If an account exists, a reset link is on its way.")},
            status=status.HTTP_202_ACCEPTED,
        )


class PasswordResetConfirmView(PublicAPIView):
    serializer_class = PasswordResetConfirmSerializer

    def post(self, request):
        data = self.validated(request)
        user = services.user_for_password_reset(uid=data["uid"], token=data["token"])
        check_password(data["new_password"], user, "new_password")
        services.reset_password(user, data["new_password"])
        return Response({"detail": _("Your password is changed. You can log in now.")})


class LogoutView(APIView):
    def post(self, request):
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class ProfileView(APIView):
    def get(self, request):
        user = request.user
        profile = profile_services.get_profile(user)
        data = {
            "first_name": user.first_name,
            "last_name": user.last_name,
            "language": profile.language,
            "timezone": profile.timezone,
            "level": profile.level,
            "daily_minutes": profile.daily_minutes,
            "reminder_time": profile.reminder_time,
            "study_days": profile_services.get_availability(user),
        }
        return Response(ProfileSerializer(data).data)

    def patch(self, request):
        serializer = ProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        study_days = {
            day["weekday"]: (day["is_active"], day["start_time"])
            for day in data.pop("study_days", [])
        }
        try:
            profile_services.update_profile(request.user, data=data, study_days=study_days)
        except AccountError as error:
            return Response({"code": error.code, "detail": str(error)}, status=error.status_code)
        return self.get(request)
