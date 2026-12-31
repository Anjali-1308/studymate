from django.contrib import admin

from .models import RescheduleHistory, StudySession


@admin.register(StudySession)
class StudySessionAdmin(admin.ModelAdmin):
    """For support only: administrators can look, but timetables belong to their users."""

    list_display = ("starts_at", "user", "topic", "kind", "minutes", "status", "is_locked")
    list_filter = ("status", "kind")
    search_fields = ("user__email", "topic__title")
    list_select_related = ("user", "topic")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(RescheduleHistory)
class RescheduleHistoryAdmin(admin.ModelAdmin):
    list_display = ("session", "status", "old_start", "new_start", "created_at")
    list_filter = ("status",)
    list_select_related = ("session",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
