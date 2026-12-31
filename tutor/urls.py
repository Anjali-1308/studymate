from django.urls import path

from . import views

app_name = "tutor"

urlpatterns = [
    path("start/", views.StartView.as_view(), name="start"),
    path("<int:goal_id>/<int:topic_id>/", views.NotesView.as_view(), name="notes"),
]
