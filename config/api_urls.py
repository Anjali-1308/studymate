from django.urls import include, path

urlpatterns = [
    path("auth/", include("accounts.api.urls")),
    path("syllabus/", include("syllabus.api.urls")),
    path("goals/", include("goals.api.urls")),
    path("timetable/", include("planner.api.urls")),
]
