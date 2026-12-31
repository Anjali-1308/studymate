from django.urls import path

from . import views

app_name = "goals_api"

urlpatterns = [
    path("", views.GoalListView.as_view(), name="list"),
    path("<int:pk>/", views.GoalDetailView.as_view(), name="detail"),
    path("<int:pk>/status/", views.GoalStatusView.as_view(), name="status"),
    path("<int:pk>/syllabus/", views.GoalTemplateView.as_view(), name="apply_template"),
    path("<int:pk>/topics/", views.TopicListView.as_view(), name="topics"),
    path("<int:pk>/topics/<int:topic_id>/", views.TopicDetailView.as_view(), name="topic"),
    path(
        "<int:pk>/topics/<int:topic_id>/status/",
        views.TopicStatusView.as_view(),
        name="topic_status",
    ),
    path("<int:pk>/topics/<int:topic_id>/move/", views.TopicMoveView.as_view(), name="topic_move"),
]
