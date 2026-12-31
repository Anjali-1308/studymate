"""Account business rules, shared by the web pages and the API.

Registration, resend and password reset never reveal whether an address has an
account: callers always show the same answer, and only the mailbox owner learns more.
"""

import logging

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.utils.translation import get_language, override
from django.utils.translation import gettext_lazy as _

from .exceptions import EmailNotVerified, InvalidCredentials, InvalidLink, TooManyAttempts
from .models import User, normalize_email
from .profile_services import create_profile, get_profile
from .throttling import (
    EMAIL_PER_ADDRESS,
    EMAIL_PER_IP,
    LOGIN_PER_ACCOUNT,
    LOGIN_PER_IP,
    client_ip,
)
from .tokens import email_verification_token

logger = logging.getLogger(__name__)


# --- Registration and email verification ---------------------------------------


def register_user(*, email, password, first_name, last_name="", ip=""):
    """Create an unverified account and email a verification link.

    The form and the API have already asked whether the person is 18 or older.
    """
    email = normalize_email(email)
    if not _may_send_email(email, ip):
        return

    user = User.objects.filter(email=email).first()
    if user is None:
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    email=email,
                    password=password,
                    first_name=first_name,
                    last_name=last_name,
                    adult_confirmed_at=timezone.now(),
                )
                create_profile(user, language=get_language())
        except IntegrityError:
            # The same address was registered a moment ago by another request.
            user = User.objects.get(email=email)
        else:
            _send_verification_email(user)
            return

    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        refresh = user.is_active and not user.is_email_verified
        if refresh:
            # Nobody has proved ownership yet, so the newest registration wins.
            user.first_name = first_name
            user.last_name = last_name
            user.adult_confirmed_at = timezone.now()
            user.set_password(password)
            user.save()

    if refresh:
        _send_verification_email(user)
    elif user.is_active:
        _send_email(
            user,
            subject=_("You already have a StudyMate account"),
            template="account_exists",
            context={
                "login_url": _absolute_url("accounts:login"),
                "reset_url": _absolute_url("accounts:password_reset"),
            },
        )


def resend_verification(*, email, ip=""):
    email = normalize_email(email)
    if not _may_send_email(email, ip):
        return
    user = User.objects.filter(email=email, is_active=True, email_verified_at__isnull=True).first()
    if user:
        _send_verification_email(user)


def verify_email(*, uid, token):
    with transaction.atomic():
        user = _user_from_uid(uid, lock=True)
        if (
            user is None
            or not user.is_active
            or not email_verification_token.check_token(user, token)
        ):
            raise InvalidLink
        mark_email_verified(user)
    return user


def mark_email_verified(user):
    if not user.is_email_verified:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at", "updated_at"])


# --- Login ----------------------------------------------------------------------


def authenticate_user(request, *, email, password):
    """Return the user, or raise an AccountError. Does not start a session."""
    email = normalize_email(email)
    ip = client_ip(request)
    account_key = f"{email}|{ip}"
    if LOGIN_PER_ACCOUNT.is_exceeded(account_key) or LOGIN_PER_IP.is_exceeded(ip):
        raise TooManyAttempts

    user = authenticate(request, username=email, password=password)
    if user is None:
        LOGIN_PER_ACCOUNT.hit(account_key)
        LOGIN_PER_IP.hit(ip)
        raise InvalidCredentials
    if not user.is_email_verified:
        raise EmailNotVerified

    LOGIN_PER_ACCOUNT.reset(account_key)
    return user


# --- Password reset -------------------------------------------------------------


def request_password_reset(*, email, ip=""):
    email = normalize_email(email)
    if not _may_send_email(email, ip):
        return
    user = User.objects.filter(email=email, is_active=True).first()
    if user is None or not user.has_usable_password():
        return
    _send_email(
        user,
        subject=_("Reset your StudyMate password"),
        template="password_reset",
        context={
            "reset_url": _absolute_url(
                "accounts:password_reset_confirm",
                uidb64=_encode_uid(user),
                token=default_token_generator.make_token(user),
            )
        },
    )


def user_for_password_reset(*, uid, token):
    user = _user_from_uid(uid)
    if user is None or not user.is_active or not default_token_generator.check_token(user, token):
        raise InvalidLink
    return user


def reset_password(user, new_password):
    """Set the password. Django then rejects the user's other sessions."""
    user.set_password(new_password)
    user.save()
    # The link arrived by email, which also proves the address.
    mark_email_verified(user)


# --- Helpers --------------------------------------------------------------------


def _may_send_email(email, ip):
    """Count one email request. A blocked address stays silent; a blocked IP is told."""
    if EMAIL_PER_IP.is_exceeded(ip):
        raise TooManyAttempts
    EMAIL_PER_IP.hit(ip)
    if EMAIL_PER_ADDRESS.is_exceeded(email):
        return False
    EMAIL_PER_ADDRESS.hit(email)
    return True


def _send_verification_email(user):
    _send_email(
        user,
        subject=_("Verify your email for StudyMate"),
        template="verify_email",
        context={
            "verify_url": _absolute_url(
                "accounts:verify_email",
                uidb64=_encode_uid(user),
                token=email_verification_token.make_token(user),
            )
        },
    )


def _send_email(user, *, subject, template, context):
    # Written in the account owner's language, whoever triggered the email.
    with override(get_profile(user).language):
        subject = str(subject)
        body = render_to_string(f"accounts/emails/{template}.txt", {"user": user, **context})
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email])
    except Exception:
        # The account is already saved and the user can ask for another email.
        logger.exception("Could not send the '%s' email to user %s", template, user.pk)


def _absolute_url(name, **kwargs):
    return f"{settings.SITE_URL}{reverse(name, kwargs=kwargs)}"


def _encode_uid(user):
    return urlsafe_base64_encode(force_bytes(user.pk))


def _user_from_uid(uid, *, lock=False):
    users = User.objects.select_for_update() if lock else User.objects
    try:
        return users.get(pk=urlsafe_base64_decode(uid).decode())
    except (ValueError, OverflowError, User.DoesNotExist):
        return None
