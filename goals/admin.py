from django.contrib import admin

from .models import LearningGoal


@admin.register(LearningGoal)
class LearningGoalAdmin(admin.ModelAdmin):
    """For support only: administrators can look, but goals belong to their users."""

    list_display = ("title", "user", "subject", "status", "target_date")
    list_filter = ("status", "level")
    search_fields = ("title", "subject", "user__email")
    list_select_related = ("user",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
