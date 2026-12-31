from django.contrib import admin

from .models import Course, TopicNote


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    """Delete a bad course, and the next learner gets a new one."""

    list_display = ("title", "language", "is_exam", "ai_model", "created_at")
    list_filter = ("language", "is_exam")
    search_fields = ("title",)
    readonly_fields = ("key", "ai_model", "created_at")


@admin.register(TopicNote)
class TopicNoteAdmin(admin.ModelAdmin):
    list_display = ("topic_title", "course_title", "language", "style", "ai_model", "created_at")
    list_filter = ("language", "style")
    search_fields = ("topic_title", "course_title")
    readonly_fields = ("key", "ai_model", "created_at")
