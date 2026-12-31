"""Game rounds and practice mode."""

import datetime
import math
import random

from django.db import transaction
from django.db.models import Max
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import Level, User
from gamification.services import Reason, award
from goals.models import LearningTopic
from goals.topic_services import set_status
from progress.models import StudyActivityLog
from progress.services import local_date, record_activity

from . import exercises
from .exceptions import AnswerIncomplete, NoExercises
from .models import ExerciseSubmission, GameRound, GameSetting

Game = GameRound.Game

# Used until an administrator adds a game setting.
ROUND_SIZE = 5
CHALLENGE_SIZE = 10
CHALLENGE_SECONDS = 180
GRACE_SECONDS = 3
POINTS = {Level.BEGINNER: 10, Level.INTERMEDIATE: 15, Level.ADVANCED: 20}
HINT_COST = 5
SOLVED_PER_LEVEL = 5


# --- Reads ----------------------------------------------------------------------------


def exercise_pool(topic):
    """Exercises of the topic, then those of earlier topics in the goal for revision."""
    if topic.catalog_topic_id is None:
        return [], []
    earlier = LearningTopic.objects.filter(
        goal_id=topic.goal_id, sequence__lt=topic.sequence, catalog_topic__isnull=False
    ).values_list("catalog_topic_id", flat=True)
    found = exercises.exercises_for({topic.catalog_topic_id, *earlier})
    own = found.pop(topic.catalog_topic_id, [])
    return own, [exercise for items in found.values() for exercise in items]


def game_settings():
    """The setting of every game, by its value."""
    saved = {setting.game: setting for setting in GameSetting.objects.all()}
    challenge = GameSetting(game=Game.CHALLENGE, size=CHALLENGE_SIZE, seconds=CHALLENGE_SECONDS)
    return {
        game.value: saved.get(game.value)
        or (challenge if game == Game.CHALLENGE else GameSetting(game=game, size=ROUND_SIZE))
        for game in Game
    }


def games_for_topic(topic):
    """The enabled games that have at least one exercise of this topic."""
    own, _earlier = exercise_pool(topic)
    kinds = {exercise.kind for exercise in own}
    settings = game_settings()
    return [
        game
        for game in Game
        if settings[game.value].is_enabled
        and (game.value in kinds or (game == Game.CHALLENGE and own))
    ]


def finished_rounds(user, topic):
    return GameRound.objects.filter(user=user, topic=topic, finished_at__isnull=False)


def best_points(user, topic):
    rounds = finished_rounds(user, topic).order_by().values("game").annotate(best=Max("points"))
    return {item["game"]: item["best"] for item in rounds}


def open_round(user, topic):
    return GameRound.objects.filter(user=user, topic=topic, finished_at__isnull=True).first()


def round_for_user(user, topic, round_id):
    """The user's own round, or a 404 response."""
    return get_object_or_404(GameRound, user=user, topic=topic, pk=round_id)


def submissions_of(game_round):
    return game_round.submissions.select_related("exercise")


def player_level(user):
    """Grows with the number of different exercises solved, so repeating one is no shortcut."""
    solved = len(exercises.solved_exercises(user))
    return {
        "level": 1 + solved // SOLVED_PER_LEVEL,
        "solved": solved,
        "to_next": SOLVED_PER_LEVEL - solved % SOLVED_PER_LEVEL,
    }


def seconds_left(game_round):
    if game_round.ends_at is None:
        return None
    return max(0, math.ceil((game_round.ends_at - timezone.now()).total_seconds()))


def exercise_for_topic(topic, slug):
    for exercise in exercises.exercises_for_topic(topic):
        if exercise.slug == slug:
            return exercise
    raise Http404


# --- Games ----------------------------------------------------------------------------


@transaction.atomic
def start_round(user, topic, game):
    """Start a round. An unfinished round of the same topic is dropped."""
    _lock(user)
    pools = exercise_pool(topic)
    if game != Game.CHALLENGE:
        pools = [[item for item in pool if item.kind == game] for pool in pools]
    own, earlier = pools
    setting = game_settings()[game]
    if not own or not setting.is_enabled:
        raise NoExercises
    size = setting.size
    chosen = random.sample(own, min(size, len(own)))
    chosen += random.sample(earlier, min(size - len(chosen), len(earlier)))
    random.shuffle(chosen)

    GameRound.objects.filter(user=user, topic=topic, finished_at__isnull=True).delete()
    ends_at = None
    if setting.seconds:
        ends_at = timezone.now() + datetime.timedelta(seconds=setting.seconds)
    game_round = GameRound.objects.create(
        user=user, topic=topic, game=game, total=len(chosen), ends_at=ends_at
    )
    ExerciseSubmission.objects.bulk_create(
        ExerciseSubmission(
            user=user, topic=topic, round=game_round, exercise=exercise, sequence=number
        )
        for number, exercise in enumerate(chosen, start=1)
    )
    _topic_in_progress(user, topic)
    return game_round


@transaction.atomic
def current_submission(user, game_round):
    """The next open exercise. None when the round is finished or its time is over."""
    _lock(user)
    submission = _next_open(game_round)
    if submission and seconds_left(game_round) == 0:
        _finish(user, game_round)
        return None
    return submission


@transaction.atomic
def use_hint(user, game_round, submission_id):
    _lock(user)
    submission = _next_open(game_round)
    if submission and submission.pk == submission_id and submission.exercise.hint:
        submission.used_hint = True
        submission.save(update_fields=["used_hint"])


@transaction.atomic
def answer_round(user, game_round, submission_id, **raw):
    """Save the answer to the open exercise. None if it is not open any more."""
    _lock(user)
    submission = _next_open(game_round)
    if submission is None or submission.pk != submission_id:
        return None
    now = timezone.now()
    if game_round.ends_at and seconds_left(game_round) == 0:
        is_late = now > game_round.ends_at + datetime.timedelta(seconds=GRACE_SECONDS)
        try:
            response = None if is_late else _read(submission, raw)
        except AnswerIncomplete:
            response = None
        if response is None:
            _finish(user, game_round)
            return None
    else:
        response = _read(submission, raw)

    exercise = submission.exercise
    submission.response = response
    submission.is_correct = exercises.is_right(exercise, response)
    if submission.is_correct:
        submission.points = POINTS[exercise.level] - (HINT_COST if submission.used_hint else 0)
    submission.answered_at = now
    submission.save()
    _award(user, submission)
    if _next_open(game_round) is None or seconds_left(game_round) == 0:
        _finish(user, game_round)
    return submission


def _read(submission, raw):
    return exercises.read_response(submission.exercise, submission.pk, **raw)


def _next_open(game_round):
    if game_round.finished_at:
        return None
    return submissions_of(game_round).filter(answered_at__isnull=True).first()


def _finish(user, game_round):
    right = game_round.submissions.filter(is_correct=True)
    game_round.score = right.count()
    game_round.points = sum(right.values_list("points", flat=True))
    game_round.finished_at = timezone.now()
    game_round.save(update_fields=["score", "points", "finished_at"])
    if game_round.submissions.filter(answered_at__isnull=False).exists():
        record_activity(
            user,
            kind=StudyActivityLog.Kind.GAME,
            event_key=f"game:{game_round.pk}",
            topic=game_round.topic,
        )


# --- Practice -------------------------------------------------------------------------


@transaction.atomic
def practise(user, topic, exercise, **raw):
    """Check one answer. The learner may try as often as they like."""
    _lock(user)
    response = exercises.read_response(exercise, exercise.pk, **raw)
    submission = ExerciseSubmission.objects.create(
        user=user,
        topic=topic,
        exercise=exercise,
        response=response,
        is_correct=exercises.is_right(exercise, response),
        answered_at=timezone.now(),
    )
    record_activity(
        user,
        kind=StudyActivityLog.Kind.PRACTICE,
        event_key=f"practice:{topic.pk}:{local_date(user)}",
        topic=topic,
    )
    _award(user, submission)
    _topic_in_progress(user, topic)
    return submission


def _award(user, submission):
    """Points for the learner, once for each exercise. Round points are only for the game."""
    if submission.is_correct:
        exercise = submission.exercise
        award(user, Reason.EXERCISE, f"catalog-{exercise.topic_id}:{exercise.slug}")


def _lock(user):
    User.objects.select_for_update().get(pk=user.pk)


def _topic_in_progress(user, topic):
    if topic.status == LearningTopic.Status.PENDING:
        set_status(user, topic.goal_id, topic.pk, LearningTopic.Status.IN_PROGRESS)
