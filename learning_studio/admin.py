from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext as _

from .models import ContentSection, TopicContent

Review = TopicContent.ReviewStatus


class ContentSectionInline(admin.StackedInline):
    model = ContentSection
    extra = 0


@admin.register(TopicContent)
class TopicContentAdmin(admin.ModelAdmin):
    list_display = ("title", "language", "topic", "review_status", "is_published", "preview")
    list_filter = ("is_published", "review_status", "language", "topic__subject")
    list_select_related = ("topic",)
    search_fields = ("title", "topic__title")
    autocomplete_fields = ("topic",)
    # Published only through the action, which requires a review.
    readonly_fields = ("is_published", "preview")
    inlines = [ContentSectionInline]
    actions = ["mark_as_reviewed", "publish", "unpublish"]

    @admin.display(description="Preview")
    def preview(self, lesson):
        if lesson.pk is None:
            return "-"
        url = reverse("learning_studio:preview", args=[lesson.pk])
        return format_html('<a href="{}">Read it as a learner</a>', url)

    @admin.action(description="Mark selected lessons as reviewed", permissions=["change"])
    def mark_as_reviewed(self, request, queryset):
        count = queryset.update(review_status=Review.REVIEWED)
        self.message_user(request, _("Marked as checked: %(count)d") % {"count": count})

    @admin.action(description="Publish selected lessons (only reviewed)", permissions=["change"])
    def publish(self, request, queryset):
        count = queryset.filter(review_status=Review.REVIEWED).update(is_published=True)
        self.message_user(request, _("Published: %(count)d") % {"count": count})

    @admin.action(description="Unpublish selected lessons", permissions=["change"])
    def unpublish(self, request, queryset):
        count = queryset.update(is_published=False)
        self.message_user(request, _("Unpublished: %(count)d") % {"count": count})
