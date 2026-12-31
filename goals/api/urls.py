from django.urls import path

from . import views

app_name = "goals_api"

urlpatterns = [
    path("", views.GoalListView.as_view(), name="list"),
    path("<int:pk>/", views.GoalDetailView.as_view(), name="detail"),
    path("<int:pk>/status/", views.GoalStatusView.as_view(), name="status"),
]
