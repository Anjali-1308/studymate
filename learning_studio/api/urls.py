from django.urls import path

from . import views

app_name = "learning_api"

urlpatterns = [
    path("<int:goal_id>/<int:topic_id>/", views.LessonListView.as_view(), name="lessons"),
    path("<int:goal_id>/<int:topic_id>/quiz/", views.QuizListView.as_view(), name="quiz"),
    path(
        "<int:goal_id>/<int:topic_id>/quiz/<int:attempt_id>/",
        views.QuizAttemptView.as_view(),
        name="quiz_attempt",
    ),
    path("<int:goal_id>/<int:topic_id>/cards/", views.FlashcardView.as_view(), name="cards"),
    path("<int:goal_id>/<int:topic_id>/<slug:slug>/", views.LessonView.as_view(), name="lesson"),
]
