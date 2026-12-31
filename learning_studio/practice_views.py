"""Pages for quizzes and flashcards."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.generic import View

from accounts.models import Level
from goals.selectors import topic_for_user

from . import flashcards, quiz
from .exceptions import StudioError
from .models import QuizAttempt


class TopicPageView(LoginRequiredMixin, View):
    """Finds the topic first, so another user's address is a 404 response."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            self.topic = topic_for_user(request.user, kwargs["goal_id"], kwargs["topic_id"])
        return super().dispatch(request, *args, **kwargs)

    def render(self, template, **context):
        return render(self.request, template, {"topic": self.topic, **context})


def whole_number(value):
    return int(value) if value and value.isdecimal() and len(value) < 19 else None


class QuizStartView(TopicPageView):
    """The choice before a quiz, and the history of finished ones."""

    def get(self, request, goal_id, topic_id):
        return self.render(
            "learning_studio/quiz_start.html",
            levels=quiz.levels_for_topic(self.topic),
            open_attempt=quiz.open_attempt(request.user, self.topic),
            attempts=quiz.finished_attempts(request.user, self.topic)[:20],
            question_seconds=quiz.QUESTION_SECONDS,
        )

    def post(self, request, goal_id, topic_id):
        level = request.POST.get("level", "")
        try:
            attempt = quiz.start_quiz(
                request.user,
                self.topic,
                level=level if level in Level.values else "",
                is_timed=request.POST.get("timed") == "on",
            )
        except StudioError as error:
            messages.error(request, str(error))
            return redirect("learning_studio:quiz", goal_id, topic_id)
        return redirect("learning_studio:quiz_attempt", goal_id, topic_id, attempt.pk)


class QuizAttemptView(TopicPageView):
    """The open question, or the result when there is none."""

    def get(self, request, goal_id, topic_id, attempt_id):
        attempt = quiz.attempt_for_user(request.user, self.topic, attempt_id)
        answer = quiz.current_answer(request.user, attempt)
        if answer is None:
            return self.render(
                "learning_studio/quiz_result.html",
                attempt=attempt,
                answers=quiz.answers_of(attempt),
                pass_percent=QuizAttempt.PASS_PERCENT,
            )
        return self.show(attempt, answer)

    def post(self, request, goal_id, topic_id, attempt_id):
        attempt = quiz.attempt_for_user(request.user, self.topic, attempt_id)
        question_id = whole_number(request.POST.get("question"))
        try:
            answer = quiz.answer_question(
                request.user, attempt, question_id, whole_number(request.POST.get("option"))
            )
        except StudioError as error:
            messages.error(request, str(error))
            answer = None
        if answer is None:
            return redirect("learning_studio:quiz_attempt", goal_id, topic_id, attempt_id)
        return self.show(attempt, answer)

    def show(self, attempt, answer):
        return self.render(
            "learning_studio/quiz_question.html",
            attempt=attempt,
            answer=answer,
            options=quiz.shuffled_options(answer),
            seconds_left=quiz.seconds_left(answer) if answer.answered_at is None else None,
        )


class FlashcardView(TopicPageView):
    """One card at a time. With ?all=1 also cards that are not due yet."""

    def get(self, request, goal_id, topic_id):
        states = flashcards.card_states(request.user, self.topic)
        fronts = {item.card.slug: item.card.front for item in states}
        history = list(flashcards.review_history(request.user, self.topic))
        for review in history:
            review.front = fronts.get(review.progress.card_slug, "")
        practise_all = request.GET.get("all") == "1"
        state = next((item for item in states if item.is_due or practise_all), None)
        return self.render(
            "learning_studio/flashcards.html",
            state=state,
            practise_all=practise_all,
            card_count=len(states),
            due_count=sum(item.is_due for item in states),
            difficult=[
                item.card for item in states if item.progress and item.progress.is_difficult
            ],
            next_due=flashcards.next_due_date(states),
            history=history,
        )

    def post(self, request, goal_id, topic_id):
        result = request.POST.get("result")
        if result in ("known", "revision"):
            flashcards.review_card(
                request.user,
                self.topic,
                request.POST.get("card", ""),
                is_known=result == "known",
            )
        else:
            messages.error(request, _("Something went wrong. Please try again."))
        response = redirect("learning_studio:flashcards", goal_id, topic_id)
        if request.POST.get("all") == "1":
            response["Location"] += "?all=1"
        return response
