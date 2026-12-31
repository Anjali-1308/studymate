from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="register"),
    path("check-email/", views.CheckEmailView.as_view(), name="check_email"),
    path("verify/<uidb64>/<token>/", views.VerifyEmailView.as_view(), name="verify_email"),
    path(
        "resend-verification/",
        views.ResendVerificationView.as_view(),
        name="resend_verification",
    ),
    path("login/", views.LoginView.as_view(), name="login"),
    path("language/", views.set_language, name="set_language"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("profile/picture/", views.PictureView.as_view(), name="picture"),
    path("profile/picture/delete/", views.PictureDeleteView.as_view(), name="picture_delete"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("password-reset/", views.PasswordResetRequestView.as_view(), name="password_reset"),
    path(
        "password-reset/sent/",
        views.PasswordResetSentView.as_view(),
        name="password_reset_sent",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        views.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
]
