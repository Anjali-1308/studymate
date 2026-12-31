from django.urls import path

from . import views

app_name = "planner"

urlpatterns = [
    path("", views.TimetableView.as_view(), name="timetable"),
    path("generate/", views.GenerateView.as_view(), name="generate"),
    path("sessions/new/", views.SessionAddView.as_view(), name="session_add"),
    path("sessions/<int:pk>/edit/", views.SessionEditView.as_view(), name="session_edit"),
    path("sessions/<int:pk>/action/", views.SessionActionView.as_view(), name="session_action"),
]
