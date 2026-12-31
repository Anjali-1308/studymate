from django import forms
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext as _

from . import reports
from .models import (
    ContentReport,
    ContentSection,
    Flashcard,
    GameSetting,
    PracticeExercise,
    QuizOption,
    QuizQuestion,
    SharedContent,
    TopicContent,
)

Review = SharedContent.ReviewStatus


class SharedContentAdmin(admin.ModelAdmin):
    """Content is published only through the action, which requires a review."""

    list_filter = ("is_published", "review_status", "language", "topic__subject")
    list_select_related = ("topic",)
    autocomplete_fields = ("topic",)
    readonly_fields = ("is_published",)
    actions = ["mark_as_reviewed", "publish", "unpublish"]

    @admin.action(description="Mark selected items as reviewed", permissions=["change"])
    def mark_as_reviewed(self, request, queryset):
        count = queryset.update(review_status=Review.REVIEWED)
        self.message_user(request, _("Marked as checked: %(count)d") % {"count": count})

    @admin.action(description="Publish selected items (only reviewed)", permissions=["change"])
    def publish(self, request, queryset):
        count = queryset.filter(review_status=Review.REVIEWED).update(is_published=True)
        self.message_user(request, _("Published: %(count)d") % {"count": count})

    @admin.action(description="Unpublish selected items", permissions=["change"])
    def unpublish(self, request, queryset):
        count = queryset.update(is_published=False)
        self.message_user(request, _("Unpublished: %(count)d") % {"count": count})


class ContentSectionInline(admin.StackedInline):
    model = ContentSection
    extra = 0


@admin.register(TopicContent)
class TopicContentAdmin(SharedContentAdmin):
    list_display = ("title", "language", "topic", "review_status", "is_published", "preview")
    search_fields = ("title", "topic__title")
    readonly_fields = ("is_published", "preview")
    inlines = [ContentSectionInline]

    @admin.display(description="Preview")
    def preview(self, lesson):
        if lesson.pk is None:
            return "-"
        url = reverse("learning_studio:preview", args=[lesson.pk])
        return format_html('<a href="{}">Read it as a learner</a>', url)


class QuizOptionFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        options = [
            form.cleaned_data
            for form in self.forms
            if form.cleaned_data.get("text") and not form.cleaned_data.get("DELETE")
        ]
        if len(options) < 2 or sum(option["is_correct"] for option in options) != 1:
            raise forms.ValidationError("Add at least two answers, and mark exactly one as right.")


class QuizOptionInline(admin.TabularInline):
    model = QuizOption
    formset = QuizOptionFormSet
    extra = 0


@admin.register(QuizQuestion)
class QuizQuestionAdmin(SharedContentAdmin):
    list_display = ("text", "answer", "language", "topic", "level", "review_status", "is_published")
    list_filter = ("is_published", "review_status", "language", "level", "topic__subject")
    search_fields = ("text", "topic__title")
    inlines = [QuizOptionInline]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("options")

    @admin.display(description="Right answer")
    def answer(self, question):
        return ", ".join(option.text for option in question.options.all() if option.is_correct)


@admin.register(Flashcard)
class FlashcardAdmin(SharedContentAdmin):
    list_display = ("front", "back", "language", "topic", "review_status", "is_published")
    search_fields = ("front", "back", "topic__title")


@admin.register(PracticeExercise)
class PracticeExerciseAdmin(SharedContentAdmin):
    list_display = ("text", "kind", "language", "topic", "level", "review_status", "is_published")
    list_filter = ("is_published", "review_status", "language", "kind", "level", "topic__subject")
    search_fields = ("text", "code", "topic__title")


@admin.register(GameSetting)
class GameSettingAdmin(admin.ModelAdmin):
    list_display = ("game", "is_enabled", "size", "seconds")


@admin.register(ContentReport)
class ContentReportAdmin(admin.ModelAdmin):
    """Reports come from learners, so they can only be answered here."""

    list_display = ("title", "kind", "reason", "status", "created_at", "content_link")
    list_filter = ("status", "kind", "reason")
    search_fields = ("title", "message")
    readonly_fields = (
        "kind",
        "title",
        "content_link",
        "reason",
        "message",
        "status",
        "created_at",
        "closed_at",
    )
    fields = (*readonly_fields, "admin_note")
    actions = ["resolve", "reject", "unpublish_content"]

    def has_add_permission(self, request):
        return False

    @admin.display(description="Content")
    def content_link(self, report):
        content = reports.content_of(report)
        if content is None:
            return "deleted"
        name = f"admin:{content._meta.app_label}_{content._meta.model_name}_change"
        return format_html('<a href="{}">Open the content</a>', reverse(name, args=[content.pk]))

    @admin.action(description="Mark selected reports as resolved", permissions=["change"])
    def resolve(self, request, queryset):
        count = reports.close_reports(queryset, ContentReport.Status.RESOLVED)
        self.message_user(request, _("Reports closed: %(count)d") % {"count": count})

    @admin.action(description="Reject selected reports", permissions=["change"])
    def reject(self, request, queryset):
        count = reports.close_reports(queryset, ContentReport.Status.REJECTED)
        self.message_user(request, _("Reports closed: %(count)d") % {"count": count})

    @admin.action(description="Unpublish the content of selected reports", permissions=["change"])
    def unpublish_content(self, request, queryset):
        count = reports.unpublish_reported(list(queryset))
        self.message_user(request, _("Unpublished: %(count)d") % {"count": count})
