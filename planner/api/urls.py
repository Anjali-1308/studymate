from django.urls import path

from . import views

app_name = "planner_api"

urlpatterns = [
    path("", views.TimetableView.as_view(), name="timetable"),
    path("generate/", views.GenerateView.as_view(), name="generate"),
    path("sessions/", views.SessionListView.as_view(), name="sessions"),
    path("sessions/<int:pk>/", views.SessionDetailView.as_view(), name="session"),
    path("sessions/<int:pk>/done/", views.SessionDoneView.as_view(), name="session_done"),
]
