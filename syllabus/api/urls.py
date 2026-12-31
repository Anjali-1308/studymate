from django.urls import path

from . import views

app_name = "syllabus_api"

urlpatterns = [path("templates/", views.TemplateListView.as_view(), name="templates")]
