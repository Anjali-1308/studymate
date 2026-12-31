from django.urls import path

from . import management_views, views

app_name = "dashboard"

urlpatterns = [
    path("", views.LandingView.as_view(), name="landing"),
    path("dashboard/", views.HomeView.as_view(), name="home"),
    path("progress/", views.ProgressView.as_view(), name="progress"),
    path("manage/", management_views.ManagementView.as_view(), name="management"),
    path("manage/content/", management_views.ContentListView.as_view(), name="content"),
    path(
        "manage/content/<int:topic_id>/",
        management_views.ContentTopicView.as_view(),
        name="content_topic",
    ),
    path(
        "manage/content/<int:topic_id>/publish/",
        management_views.ContentPublishView.as_view(),
        name="content_publish",
    ),
]
