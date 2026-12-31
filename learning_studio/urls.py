from django.urls import path

from . import game_views, note_views, practice_views, views

app_name = "learning_studio"

urlpatterns = [
    path("notes/", note_views.NoteListView.as_view(), name="notes"),
    path("notes/new/", note_views.NoteFormView.as_view(), name="note_add"),
    path("notes/<int:pk>/", note_views.NoteView.as_view(), name="note"),
    path("notes/<int:pk>/edit/", note_views.NoteFormView.as_view(), name="note_edit"),
    path("notes/<int:pk>/delete/", note_views.NoteDeleteView.as_view(), name="note_delete"),
    path("notes/<int:pk>/revise/", note_views.NoteRevisionView.as_view(), name="note_revise"),
    path("report/<slug:kind>/<int:object_id>/", note_views.ReportView.as_view(), name="report"),
    path("preview/<int:pk>/", views.LessonPreviewView.as_view(), name="preview"),
    path("<int:goal_id>/<int:topic_id>/", views.TopicView.as_view(), name="topic"),
    # Before the lessons, because these words would also fit a lesson's slug.
    path("<int:goal_id>/<int:topic_id>/quiz/", practice_views.QuizStartView.as_view(), name="quiz"),
    path(
        "<int:goal_id>/<int:topic_id>/quiz/<int:attempt_id>/",
        practice_views.QuizAttemptView.as_view(),
        name="quiz_attempt",
    ),
    path(
        "<int:goal_id>/<int:topic_id>/cards/",
        practice_views.FlashcardView.as_view(),
        name="flashcards",
    ),
    path("<int:goal_id>/<int:topic_id>/games/", game_views.GamesView.as_view(), name="games"),
    path(
        "<int:goal_id>/<int:topic_id>/games/<int:round_id>/",
        game_views.GameRoundView.as_view(),
        name="game",
    ),
    path(
        "<int:goal_id>/<int:topic_id>/practice/",
        game_views.PracticeListView.as_view(),
        name="practice",
    ),
    path(
        "<int:goal_id>/<int:topic_id>/practice/<slug:slug>/",
        game_views.PracticeView.as_view(),
        name="exercise",
    ),
    path("<int:goal_id>/<int:topic_id>/<slug:slug>/", views.LessonView.as_view(), name="lesson"),
]
