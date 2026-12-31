from django.utils.translation import gettext as _
from rest_framework.response import Response
from rest_framework.views import APIView

from goals.selectors import topic_for_user
from learning_studio import (
    exercises,
    flashcards,
    games,
    notes,
    quiz,
    reports,
    selectors,
    services,
)
from learning_studio.exceptions import StudioError

from .serializers import (
    AnswersSerializer,
    CardReviewSerializer,
    ExerciseAnswerSerializer,
    GameRoundSerializer,
    GameStartSerializer,
    LessonListSerializer,
    NoteRevisionSerializer,
    NoteSerializer,
    QuizAnswerSerializer,
    QuizAttemptSerializer,
    QuizStartSerializer,
    ReportSerializer,
    RoundAnswerSerializer,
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


def open_exercise(exercise, seed):
    """Without the solution: that comes only after answering."""
    return {
        "slug": exercise.slug,
        "kind": exercise.kind,
        "level": exercise.level,
        "text": exercise.text,
        "code": exercise.code,
        **exercises.shown(exercise, seed),
    }


def checked(submission):
    return {
        "is_correct": submission.is_correct,
        "solution": exercises.solution(submission.exercise),
        "explanation": submission.exercise.explanation,
    }


class GameListView(StudioAPIView):
    def get(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        rounds = games.finished_rounds(request.user, topic)[:20]
        return Response(
            {
                "games": [game.value for game in games.games_for_topic(topic)],
                "player": games.player_level(request.user),
                "rounds": GameRoundSerializer(rounds, many=True).data,
            }
        )

    def post(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        serializer = GameStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        game_round = games.start_round(request.user, topic, serializer.validated_data["game"])
        return Response(GameRoundSerializer(game_round).data, status=201)


class GameRoundView(StudioAPIView):
    def get(self, request, goal_id, topic_id, round_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        game_round = games.round_for_user(request.user, topic, round_id)
        submission = games.current_submission(request.user, game_round)
        exercise = None
        if submission:
            exercise = {
                "submission": submission.pk,
                "number": submission.sequence,
                **open_exercise(submission.exercise, submission.pk),
            }
        return Response({**GameRoundSerializer(game_round).data, "exercise": exercise})

    def post(self, request, goal_id, topic_id, round_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        game_round = games.round_for_user(request.user, topic, round_id)
        serializer = RoundAnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw = dict(serializer.validated_data)
        submission = games.answer_round(request.user, game_round, raw.pop("submission"), **raw)
        if submission is None:
            detail = _("This question is not open. Load the quiz again.")
            return Response({"code": "question_not_open", "detail": detail}, status=409)
        return Response(
            {
                **checked(submission),
                "points": submission.points,
                "is_finished": game_round.finished_at is not None,
            }
        )


class PracticeListView(StudioAPIView):
    def get(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        solved = exercises.solved_exercises(request.user)
        return Response(
            [
                {
                    **open_exercise(exercise, exercise.pk),
                    "hint": exercise.hint,
                    "is_solved": (exercise.topic_id, exercise.slug) in solved,
                }
                for exercise in exercises.exercises_for_topic(topic)
            ]
        )


class PracticeView(StudioAPIView):
    def post(self, request, goal_id, topic_id, slug):
        topic = topic_for_user(request.user, goal_id, topic_id)
        exercise = games.exercise_for_topic(topic, slug)
        serializer = ExerciseAnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            checked(games.practise(request.user, topic, exercise, **serializer.validated_data))
        )


class NoteListView(StudioAPIView):
    """Up to 100 notes, the latest first. Use q to search."""

    def get(self, request):
        found = notes.notes_for_user(request.user, search=request.query_params.get("q", "")[:100])
        return Response(self.serializer(request, found[:100], many=True).data)

    def post(self, request):
        serializer = self.serializer(request, data=request.data)
        serializer.is_valid(raise_exception=True)
        note = notes.create_note(request.user, **serializer.validated_data)
        return Response(self.serializer(request, note).data, status=201)

    @staticmethod
    def serializer(request, *args, **kwargs):
        return NoteSerializer(*args, context={"request": request}, **kwargs)


class NoteView(StudioAPIView):
    def get(self, request, pk):
        note = notes.note_for_user(request.user, pk)
        return Response(NoteListView.serializer(request, note).data)

    def patch(self, request, pk):
        note = notes.note_for_user(request.user, pk)
        serializer = NoteListView.serializer(request, note, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        note = notes.update_note(request.user, pk, **serializer.validated_data)
        return Response(NoteListView.serializer(request, note).data)

    def delete(self, request, pk):
        notes.delete_note(request.user, pk)
        return Response(status=204)


class NoteRevisionView(StudioAPIView):
    def post(self, request, pk):
        notes.note_for_user(request.user, pk)
        serializer = NoteRevisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = notes.plan_revision(request.user, pk, serializer.validated_data["days"])
        return Response(NoteListView.serializer(request, note).data)


class ReportView(StudioAPIView):
    def post(self, request):
        serializer = ReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = reports.report_content(request.user, **serializer.validated_data)
        return Response(ReportSerializer(report).data, status=201)
