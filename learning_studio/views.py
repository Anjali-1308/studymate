from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.shortcuts import get_object_or_404, render
from django.utils.translation import gettext as _
from django.views.generic import View

from goals.selectors import goal_for_user, topic_for_user

from . import exercises, flashcards, notes, quiz, selectors, services
from .exceptions import StudioError
from .models import TopicContent


def lesson_sections(lesson, results=()):
    """Sections for the template. Checks carry their options and, after answering, the result."""
    by_section = {result.section.pk: result for result in results}
    return [
        {
            "section": section,
            "options": list(enumerate(section.options)),
            "result": by_section.get(section.pk),
        }
        for section in lesson.sections.all()
    ]


class TopicView(LoginRequiredMixin, View):
    """The learning page of one topic."""

    def get(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        lessons = selectors.lesson_statuses(request.user, topic)
        cards = flashcards.card_states(request.user, topic)
        return render(
            request,
            "learning_studio/topic.html",
            {
                "goal": goal_for_user(request.user, goal_id),
                "topic": topic,
                "lessons": lessons,
                "has_quiz": bool(quiz.questions_for_topic(topic)),
                "last_quiz": quiz.finished_attempts(request.user, topic).first(),
                "card_count": len(cards),
                "due_count": sum(item.is_due for item in cards),
                "notes": notes.notes_for_user(request.user, topic_id=topic.pk)[:20],
                "exercise_count": len(exercises.exercises_for_topic(topic)),
                "all_done": bool(lessons) and all(item.is_completed for item in lessons),
            },
        )


class LessonView(LoginRequiredMixin, View):
    def get(self, request, goal_id, topic_id, slug):
        topic = topic_for_user(request.user, goal_id, topic_id)
        return self.show(request, topic, selectors.lesson_for_topic(topic, slug))

    def post(self, request, goal_id, topic_id, slug):
        topic = topic_for_user(request.user, goal_id, topic_id)
        lesson = selectors.lesson_for_topic(topic, slug)
        answers = {}
        for section in lesson.sections.all():
            value = request.POST.get(f"check-{section.pk}", "")
            if value.isdecimal():
                answers[section.pk] = int(value)
        try:
            results, passed = services.submit_lesson(request.user, topic, lesson, answers)
        except StudioError as error:
            messages.error(request, str(error))
            return self.show(request, topic, lesson)
        if passed:
            messages.success(request, _("Well done! This lesson is complete."))
        else:
            messages.warning(
                request, _("Not all answers are right yet. Read the hints and try again.")
            )
        return self.show(request, topic, lesson, results)

    def show(self, request, topic, lesson, results=()):
        lessons = selectors.lesson_statuses(request.user, topic)
        slugs = [item.lesson.slug for item in lessons]
        position = slugs.index(lesson.slug)
        return render(
            request,
            "learning_studio/lesson.html",
            {
                "topic": topic,
                "lesson": lesson,
                "sections": lesson_sections(lesson, results),
                "is_completed": lessons[position].is_completed,
                "next_slug": slugs[position + 1] if position + 1 < len(slugs) else None,
            },
        )


class LessonPreviewView(LoginRequiredMixin, UserPassesTestMixin, View):
    """Lets administrators read a lesson as learners will see it, before publishing."""

    raise_exception = True

    def test_func(self):
        return self.request.user.is_staff

    def get(self, request, pk):
        lesson = get_object_or_404(TopicContent, pk=pk)
        return render(
            request,
            "learning_studio/lesson.html",
            {"lesson": lesson, "sections": lesson_sections(lesson), "is_preview": True},
        )
