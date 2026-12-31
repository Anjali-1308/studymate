from django.urls import path

from . import views

app_name = "planner_api"

urlpatterns = [
    path("", views.TimetableView.as_view(), name="timetable"),
    path("generate/", views.GenerateView.as_view(), name="generate"),
    path("sessions/", views.SessionListView.as_view(), name="sessions"),
    path("sessions/<int:pk>/", views.SessionDetailView.as_view(), name="session"),
    path("sessions/<int:pk>/done/", views.SessionDoneView.as_view(), name="session_done"),
    path("sessions/<int:pk>/start/", views.SessionStartView.as_view(), name="session_start"),
    path("study-now/", views.StudyNowView.as_view(), name="study_now"),
    path("missed/", views.MissedListView.as_view(), name="missed"),
    path("missed/accept-all/", views.AcceptAllView.as_view(), name="accept_all"),
    path("missed/<int:pk>/accept/", views.AcceptView.as_view(), name="accept"),
    path("missed/<int:pk>/reschedule/", views.RescheduleView.as_view(), name="reschedule"),
    path("missed/<int:pk>/reject/", views.RejectView.as_view(), name="reject"),
]
