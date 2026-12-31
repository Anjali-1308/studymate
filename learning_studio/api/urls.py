from django.urls import path

from . import views

app_name = "learning_api"

urlpatterns = [
    path("<int:goal_id>/<int:topic_id>/", views.LessonListView.as_view(), name="lessons"),
    path("<int:goal_id>/<int:topic_id>/<slug:slug>/", views.LessonView.as_view(), name="lesson"),
]
