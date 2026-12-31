from django.conf import settings
from django.utils import timezone, translation

from .profile_services import get_profile


class UserPreferencesMiddleware:
    """Uses a logged-in user's own language and timezone for the whole request.

    Visitors get their language from LocaleMiddleware: the cookie, then the browser.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            return self.get_response(request)

        profile = get_profile(request.user)
        with timezone.override(profile.timezone), translation.override(profile.language):
            request.LANGUAGE_CODE = profile.language
            response = self.get_response(request)
            response.headers.setdefault("Content-Language", profile.language)

        # Keep the choice for the login page after logging out.
        name = settings.LANGUAGE_COOKIE_NAME
        if name not in response.cookies and request.COOKIES.get(name) != profile.language:
            response.set_cookie(
                name,
                profile.language,
                max_age=settings.LANGUAGE_COOKIE_AGE,
                path=settings.LANGUAGE_COOKIE_PATH,
                domain=settings.LANGUAGE_COOKIE_DOMAIN,
                secure=settings.LANGUAGE_COOKIE_SECURE,
                httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
                samesite=settings.LANGUAGE_COOKIE_SAMESITE,
            )
        return response
