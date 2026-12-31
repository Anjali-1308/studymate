from django.urls import path

from . import views

app_name = "learning_api"

urlpatterns = [
    path("notes/", views.NoteListView.as_view(), name="notes"),
    path("notes/<int:pk>/", views.NoteView.as_view(), name="note"),
    path("notes/<int:pk>/revision/", views.NoteRevisionView.as_view(), name="note_revision"),
    path("reports/", views.ReportView.as_view(), name="reports"),
    path("<int:goal_id>/<int:topic_id>/", views.LessonListView.as_view(), name="lessons"),
    path("<int:goal_id>/<int:topic_id>/quiz/", views.QuizListView.as_view(), name="quiz"),
    path(
        "<int:goal_id>/<int:topic_id>/quiz/<int:attempt_id>/",
        views.QuizAttemptView.as_view(),
        name="quiz_attempt",
    ),
    path("<int:goal_id>/<int:topic_id>/cards/", views.FlashcardView.as_view(), name="cards"),
    path("<int:goal_id>/<int:topic_id>/games/", views.GameListView.as_view(), name="games"),
    path(
        "<int:goal_id>/<int:topic_id>/games/<int:round_id>/",
        views.GameRoundView.as_view(),
        name="game",
    ),
    path(
        "<int:goal_id>/<int:topic_id>/practice/",
        views.PracticeListView.as_view(),
        name="practice",
    ),
    path(
        "<int:goal_id>/<int:topic_id>/practice/<slug:slug>/",
        views.PracticeView.as_view(),
        name="exercise",
    ),
    path("<int:goal_id>/<int:topic_id>/<slug:slug>/", views.LessonView.as_view(), name="lesson"),
]
