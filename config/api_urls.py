from django.urls import include, path

urlpatterns = [
    path("auth/", include("accounts.api.urls")),
    path("goals/", include("goals.api.urls")),
]
