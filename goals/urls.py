from django.urls import path

from . import topic_views, views

app_name = "goals"

urlpatterns = [
    path("", views.GoalListView.as_view(), name="list"),
    path("start/", views.GoalStartView.as_view(), name="start"),
    path("new/", views.GoalCreateView.as_view(), name="create"),
    path("<int:pk>/", views.GoalDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", views.GoalEditView.as_view(), name="edit"),
    path("<int:pk>/status/", views.GoalStatusView.as_view(), name="status"),
    path("<int:pk>/delete/", views.GoalDeleteView.as_view(), name="delete"),
    path("<int:pk>/syllabus/", topic_views.ApplyTemplateView.as_view(), name="apply_template"),
    path("<int:pk>/topics/new/", topic_views.TopicAddView.as_view(), name="topic_add"),
    path("<int:pk>/topics/list/", topic_views.TopicBulkAddView.as_view(), name="topic_bulk_add"),
    path(
        "<int:pk>/topics/<int:topic_id>/edit/",
        topic_views.TopicEditView.as_view(),
        name="topic_edit",
    ),
    path(
        "<int:pk>/topics/<int:topic_id>/action/",
        topic_views.TopicActionView.as_view(),
        name="topic_action",
    ),
]
