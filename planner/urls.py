from django.urls import path

from . import views

app_name = "planner"

urlpatterns = [
    path("", views.TimetableView.as_view(), name="timetable"),
    path("generate/", views.GenerateView.as_view(), name="generate"),
    path("missed/accept-all/", views.AcceptAllView.as_view(), name="accept_all"),
    path("study-now/<int:goal_id>/<int:topic_id>/", views.StudyNowView.as_view(), name="study_now"),
    path("sessions/<int:pk>/study/", views.StudyView.as_view(), name="study"),
    path("sessions/new/", views.SessionAddView.as_view(), name="session_add"),
    path("sessions/<int:pk>/edit/", views.SessionEditView.as_view(), name="session_edit"),
    path("sessions/<int:pk>/action/", views.SessionActionView.as_view(), name="session_action"),
]
