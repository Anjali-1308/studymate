from django.urls import path

from . import views

app_name = "learning_studio"

urlpatterns = [
    path("preview/<int:pk>/", views.LessonPreviewView.as_view(), name="preview"),
    path("<int:goal_id>/<int:topic_id>/", views.TopicView.as_view(), name="topic"),
    path("<int:goal_id>/<int:topic_id>/<slug:slug>/", views.LessonView.as_view(), name="lesson"),
]
