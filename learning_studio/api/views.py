from django.utils.translation import gettext as _
from rest_framework.response import Response
from rest_framework.views import APIView

from goals.selectors import topic_for_user
from learning_studio import flashcards, quiz, selectors, services
from learning_studio.exceptions import StudioError

from .serializers import (
    AnswersSerializer,
    CardReviewSerializer,
    LessonListSerializer,
    QuizAnswerSerializer,
    QuizAttemptSerializer,
    QuizStartSerializer,
    SectionSerializer,
)


class StudioAPIView(APIView):
    def handle_exception(self, exc):
        if isinstance(exc, StudioError):
            return Response({"code": exc.code, "detail": str(exc)}, status=exc.status_code)
        return super().handle_exception(exc)


class LessonListView(StudioAPIView):
    def get(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        lessons = selectors.lesson_statuses(request.user, topic)
        return Response(LessonListSerializer(lessons, many=True).data)


class LessonView(StudioAPIView):
    def get(self, request, goal_id, topic_id, slug):
        topic = topic_for_user(request.user, goal_id, topic_id)
        lesson = selectors.lesson_for_topic(topic, slug)
        sections = SectionSerializer(lesson.sections.all(), many=True).data
        return Response(
            {
                "slug": lesson.slug,
                "title": lesson.title,
                "language": lesson.language,
                "sections": sections,
            }
        )

    def post(self, request, goal_id, topic_id, slug):
        topic = topic_for_user(request.user, goal_id, topic_id)
        lesson = selectors.lesson_for_topic(topic, slug)
        serializer = AnswersSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        results, passed = services.submit_lesson(
            request.user, topic, lesson, serializer.validated_data.get("answers", {})
        )
        return Response(
            {
                "is_completed": passed,
                "results": [
                    {
                        "section": result.section.pk,
                        "is_right": result.is_right,
                        "explanation": result.section.explanation,
                    }
                    for result in results
                ],
            }
        )


def open_question(answer):
    """Without the right answer: that comes only after answering."""
    return {
        "id": answer.pk,
        "number": answer.sequence,
        "text": answer.question.text,
        "code": answer.question.code,
        "options": [
            {"id": option.pk, "text": option.text} for option in quiz.shuffled_options(answer)
        ],
        "seconds_left": quiz.seconds_left(answer),
    }


class QuizListView(StudioAPIView):
    """Finished quizzes, and starting a new one."""

    def get(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        attempts = quiz.finished_attempts(request.user, topic)[:20]
        return Response(QuizAttemptSerializer(attempts, many=True).data)

    def post(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        serializer = QuizStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        attempt = quiz.start_quiz(
            request.user,
            topic,
            level=serializer.validated_data.get("level", ""),
            is_timed=serializer.validated_data["is_timed"],
        )
        return Response(QuizAttemptSerializer(attempt).data, status=201)


class QuizAttemptView(StudioAPIView):
    def get(self, request, goal_id, topic_id, attempt_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        attempt = quiz.attempt_for_user(request.user, topic, attempt_id)
        answer = quiz.current_answer(request.user, attempt)
        return Response(
            {
                **QuizAttemptSerializer(attempt).data,
                "question": open_question(answer) if answer else None,
            }
        )

    def post(self, request, goal_id, topic_id, attempt_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        attempt = quiz.attempt_for_user(request.user, topic, attempt_id)
        serializer = QuizAnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        answer = quiz.answer_question(request.user, attempt, data["question"], data.get("option"))
        if answer is None:
            detail = _("This question is not open. Load the quiz again.")
            return Response({"code": "question_not_open", "detail": detail}, status=409)
        right = next(option for option in answer.question.options.all() if option.is_correct)
        return Response(
            {
                "is_correct": answer.is_correct,
                "is_late": answer.is_late,
                "right_option": right.pk,
                "explanation": answer.question.explanation,
                "is_finished": attempt.finished_at is not None,
            }
        )


class FlashcardView(StudioAPIView):
    def get(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        return Response(
            [
                {
                    "slug": state.card.slug,
                    "front": state.card.front,
                    "back": state.card.back,
                    "is_due": state.is_due,
                    "due_date": state.progress.due_date if state.progress else None,
                    "is_difficult": bool(state.progress and state.progress.is_difficult),
                }
                for state in flashcards.card_states(request.user, topic)
            ]
        )

    def post(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        serializer = CardReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        progress = flashcards.review_card(
            request.user, topic, data["card"], is_known=data["is_known"]
        )
        return Response({"slug": progress.card_slug, "due_date": progress.due_date})
