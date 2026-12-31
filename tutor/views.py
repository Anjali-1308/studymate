from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.generic import View

from goals.exceptions import GoalError
from goals.selectors import topic_for_user
from learning_studio.selectors import lessons_for_topic

from . import ai, selectors, services
from .exceptions import TutorError
from .models import TopicNote


class StartView(LoginRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request):
        text = request.POST.get("q", "")
        try:
            goal, is_new = services.start_course(request.user, text)
        except (TutorError, GoalError) as error:
            messages.error(request, str(error))
            return redirect(f"{reverse('dashboard:home')}?{urlencode({'q': text[:150]})}")
        if is_new:
            messages.success(request, _("Your course and your timetable are ready."))
        else:
            messages.info(request, _("You already have this course."))
        return redirect("goals:detail", goal.pk)


class NotesView(LoginRequiredMixin, View):
    """Ready notes for a topic, an easier explanation, and answers to questions."""

    def get(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        language = services.current_language()
        note = selectors.saved_note(topic, language)
        easy = None
        if "easy" in request.GET:
            easy = selectors.saved_note(topic, language, TopicNote.Style.EASY)
        connected = ai.is_connected()
        return render(
            request,
            "tutor/notes.html",
            {
                "topic": topic,
                "note": note,
                "easy": easy,
                "questions": selectors.questions_for(request.user, topic)[:10],
                "is_exam": selectors.is_exam(topic.goal),
                "has_lessons": bool(lessons_for_topic(topic)),
                "is_connected": connected,
                # After an error the learner decides whether to try again.
                "start_now": connected and not note and "error" not in request.GET,
                **selectors.neighbours(request.user, topic),
            },
        )

    def post(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        page = reverse("tutor:notes", args=[goal_id, topic_id])
        action = request.POST.get("action")
        try:
            if action == "easy":
                services.make_note(request.user, topic, TopicNote.Style.EASY)
                return redirect(f"{page}?easy=1#easy")
            if action == "ask":
                question = services.ask_question(
                    request.user, topic, request.POST.get("question", "")
                )
                return redirect(f"{page}#question-{question.pk}")
            if action == "done":
                services.finish_topic(request.user, topic)
                return self.go_on(request, topic)
            services.make_note(request.user, topic)
        except TutorError as error:
            messages.error(request, str(error))
            return redirect(f"{page}?error=1")
        return redirect(page)

    def go_on(self, request, topic):
        following = selectors.neighbours(request.user, topic)["next"]
        if following:
            messages.success(request, _("Well done! This is the next topic."))
            return redirect("tutor:notes", topic.goal_id, following.pk)
        messages.success(request, _("Well done! This was the last topic."))
        return redirect("goals:detail", topic.goal_id)
