from django.contrib import admin

from .models import Achievement


@admin.register(Achievement)
class AchievementAdmin(admin.ModelAdmin):
    list_display = ("title", "title_hi", "metric", "threshold", "is_active")
    list_filter = ("is_active", "metric")
    search_fields = ("title", "title_hi")
    prepopulated_fields = {"slug": ["title"]}
