from django import forms
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext as _

from .models import (
    ContentSection,
    Flashcard,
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
