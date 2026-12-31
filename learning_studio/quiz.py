"""Quizzes: one question at a time, with an explanation after every answer."""

import datetime
import math
import random

from django.db import transaction
from django.db.models import OuterRef, Prefetch, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import Level, User
from gamification.services import Reason, award, topic_key
from goals.models import LearningGoal, LearningTopic
from goals.topic_services import set_status
from progress.models import StudyActivityLog
from progress.services import record_activity

from .completion import complete_topic_if_done
from .exceptions import ChooseAnAnswer, NoQuestions
from .models import QuizAnswer, QuizAttempt, QuizQuestion
from .selectors import in_best_language

QUIZ_SIZE = 10
QUESTION_SECONDS = 60
# For the way from the browser to the server.
GRACE_SECONDS = 3


# --- Reads ----------------------------------------------------------------------------


def questions_for_topic(topic, level=""):
    if topic.catalog_topic_id is None:
        return []
    questions = QuizQuestion.objects.filter(topic_id=topic.catalog_topic_id, is_published=True)
    if level:
        questions = questions.filter(level=level)
    return in_best_language(questions)


def levels_for_topic(topic):
    """The levels that have questions, for the choice before a quiz."""
    found = {question.level for question in questions_for_topic(topic)}
    return [(value, label) for value, label in Level.choices if value in found]


def finished_attempts(user, topic):
    return QuizAttempt.objects.filter(user=user, topic=topic, finished_at__isnull=False)


def open_attempt(user, topic):
    return QuizAttempt.objects.filter(user=user, topic=topic, finished_at__isnull=True).first()


def attempt_for_user(user, topic, attempt_id):
    """The user's own attempt, or a 404 response."""
    return get_object_or_404(QuizAttempt, user=user, topic=topic, pk=attempt_id)


def answers_of(attempt):
    return attempt.answers.select_related("question", "option").prefetch_related(
        Prefetch("question__options")
    )


def shuffled_options(answer):
    """The options in an order that stays the same when the page is loaded again."""
    options = list(answer.question.options.all())
    if answer.question.kind == QuizQuestion.Kind.MCQ:
        random.Random(answer.pk).shuffle(options)
    return options


def seconds_left(answer):
    if not answer.attempt.is_timed or answer.shown_at is None:
        return None
    passed = (timezone.now() - answer.shown_at).total_seconds()
    return max(0, math.ceil(QUESTION_SECONDS - passed))


def weak_topics(user, limit=5):
    """Topics of active goals whose latest quiz was not passed."""
    latest = (
        QuizAttempt.objects.filter(user=user, topic=OuterRef("topic"), finished_at__isnull=False)
        .order_by("-finished_at", "-id")
        .values("pk")[:1]
    )
    attempts = QuizAttempt.objects.filter(
        user=user, topic__goal__status=LearningGoal.Status.ACTIVE, pk=Subquery(latest)
    ).select_related("topic__goal")
    weak = [attempt for attempt in attempts if not attempt.is_passed]
    return sorted(weak, key=lambda attempt: attempt.score / attempt.total)[:limit]


# --- Writes ---------------------------------------------------------------------------


@transaction.atomic
def start_quiz(user, topic, *, level="", is_timed=False):
    """Start a new round. An unfinished round of the same topic is dropped."""
    _lock(user)
    questions = questions_for_topic(topic, level)
    if not questions:
        raise NoQuestions
    chosen = random.sample(questions, min(QUIZ_SIZE, len(questions)))
    QuizAttempt.objects.filter(user=user, topic=topic, finished_at__isnull=True).delete()
    attempt = QuizAttempt.objects.create(
        user=user, topic=topic, level=level, is_timed=is_timed, total=len(chosen)
    )
    QuizAnswer.objects.bulk_create(
        QuizAnswer(attempt=attempt, question=question, sequence=number)
        for number, question in enumerate(chosen, start=1)
    )
    if topic.status == LearningTopic.Status.PENDING:
        set_status(user, topic.goal_id, topic.pk, LearningTopic.Status.IN_PROGRESS)
    return attempt


@transaction.atomic
def current_answer(user, attempt):
    """The next open question. Its time starts when it is shown first, not again on reload."""
    _lock(user)
    answer = answers_of(attempt).filter(answered_at__isnull=True).first()
    if answer and answer.shown_at is None:
        answer.shown_at = timezone.now()
        answer.save(update_fields=["shown_at"])
    return answer


@transaction.atomic
def answer_question(user, attempt, answer_id, option_id):
    """Save the answer to the open question. Returns None if it was answered before.

    An answer after the time is over counts as wrong. Without an option there is only
    something to save when the time is over.
    """
    _lock(user)
    answer = answers_of(attempt).filter(answered_at__isnull=True).first()
    if answer is None or answer.pk != answer_id or answer.shown_at is None:
        return None
    option = next((item for item in answer.question.options.all() if item.pk == option_id), None)
    now = timezone.now()
    allowed = datetime.timedelta(seconds=QUESTION_SECONDS + GRACE_SECONDS)
    is_over = attempt.is_timed and seconds_left(answer) == 0
    if option is None and not is_over:
        raise ChooseAnAnswer
    answer.is_late = attempt.is_timed and (option is None or now - answer.shown_at > allowed)
    answer.option = option
    answer.is_correct = option is not None and option.is_correct and not answer.is_late
    answer.answered_at = now
    answer.save()
    if not attempt.answers.filter(answered_at__isnull=True).exists():
        _finish(user, attempt, now)
    return answer


def _finish(user, attempt, now):
    attempt.score = attempt.answers.filter(is_correct=True).count()
    attempt.finished_at = now
    attempt.save(update_fields=["score", "finished_at"])
    record_activity(
        user,
        kind=StudyActivityLog.Kind.QUIZ,
        event_key=f"quiz:{attempt.pk}",
        topic=attempt.topic,
    )
    if attempt.is_passed:
        award(user, Reason.QUIZ, topic_key(attempt.topic))
        complete_topic_if_done(user, attempt.topic)


def _lock(user):
    User.objects.select_for_update().get(pk=user.pk)
