"""Pages for games and practice mode."""

from django.contrib import messages
from django.shortcuts import redirect
from django.utils.translation import gettext as _

from accounts.models import Level

from . import exercises, games
from .exceptions import StudioError
from .models import GameRound
from .practice_views import TopicPageView, whole_number


def raw_answer(data):
    return {
        "text": data.get("text", ""),
        "choices": [whole_number(value) for value in data.getlist("choices")],
        "line": whole_number(data.get("line")),
    }


class GamesView(TopicPageView):
    """Choose a game, and see earlier results."""

    def get(self, request, goal_id, topic_id):
        best = games.best_points(request.user, self.topic)
        settings = games.game_settings()
        return self.render(
            "learning_studio/games.html",
            games=[
                {
                    "value": game.value,
                    "label": game.label,
                    "best": best.get(game.value),
                    "seconds": settings[game.value].seconds,
                }
                for game in games.games_for_topic(self.topic)
            ],
            open_round=games.open_round(request.user, self.topic),
            rounds=games.finished_rounds(request.user, self.topic)[:10],
            player=games.player_level(request.user),
        )

    def post(self, request, goal_id, topic_id):
        game = request.POST.get("game")
        if game not in GameRound.Game.values:
            return redirect("learning_studio:games", goal_id, topic_id)
        try:
            game_round = games.start_round(request.user, self.topic, game)
        except StudioError as error:
            messages.error(request, str(error))
            return redirect("learning_studio:games", goal_id, topic_id)
        return redirect("learning_studio:game", goal_id, topic_id, game_round.pk)


class GameRoundView(TopicPageView):
    """The open exercise, or the result when there is none."""

    def get(self, request, goal_id, topic_id, round_id):
        game_round = games.round_for_user(request.user, self.topic, round_id)
        submission = games.current_submission(request.user, game_round)
        if submission is None:
            return self.render(
                "learning_studio/game_result.html",
                round=game_round,
                results=[
                    {
                        "submission": item,
                        "exercise": item.exercise,
                        "solution": exercises.solution(item.exercise),
                    }
                    for item in games.submissions_of(game_round)
                ],
                player=games.player_level(request.user),
            )
        return self.show(game_round, submission)

    def post(self, request, goal_id, topic_id, round_id):
        game_round = games.round_for_user(request.user, self.topic, round_id)
        submission_id = whole_number(request.POST.get("submission"))
        submission = None
        if request.POST.get("action") == "hint":
            games.use_hint(request.user, game_round, submission_id)
        else:
            try:
                submission = games.answer_round(
                    request.user, game_round, submission_id, **raw_answer(request.POST)
                )
            except StudioError as error:
                messages.error(request, str(error))
        # With a time limit every second counts, so the explanations wait until the end.
        if submission is None or game_round.ends_at:
            return redirect("learning_studio:game", goal_id, topic_id, round_id)
        return self.show(game_round, submission)

    def show(self, game_round, submission):
        exercise = submission.exercise
        return self.render(
            "learning_studio/game_round.html",
            round=game_round,
            submission=submission,
            exercise=exercise,
            shown=exercises.shown(exercise, submission.pk),
            solution=exercises.solution(exercise) if submission.answered_at else "",
            seconds_left=games.seconds_left(game_round),
        )


class PracticeListView(TopicPageView):
    def get(self, request, goal_id, topic_id):
        found = exercises.exercises_for_topic(self.topic)
        level = request.GET.get("level", "")
        solved = exercises.solved_exercises(request.user)
        present = {item.level for item in found}
        return self.render(
            "learning_studio/practice.html",
            has_exercises=bool(found),
            items=[
                {"exercise": item, "is_solved": (item.topic_id, item.slug) in solved}
                for item in found
                if level not in Level.values or item.level == level
            ],
            levels=[(value, label) for value, label in Level.choices if value in present],
            level=level,
        )


class PracticeView(TopicPageView):
    """One exercise, without time or points. The solution is one click away."""

    def get(self, request, goal_id, topic_id, slug):
        return self.show(games.exercise_for_topic(self.topic, slug))

    def post(self, request, goal_id, topic_id, slug):
        exercise = games.exercise_for_topic(self.topic, slug)
        submission = None
        try:
            submission = games.practise(
                request.user, self.topic, exercise, **raw_answer(request.POST)
            )
        except StudioError as error:
            messages.error(request, str(error))
        else:
            if submission.is_correct:
                messages.success(request, _("Right."))
            else:
                messages.warning(request, _("Not yet. Try again, or look at the hint."))
        return self.show(exercise, submission)

    def show(self, exercise, submission=None):
        slugs = [item.slug for item in exercises.exercises_for_topic(self.topic)]
        position = slugs.index(exercise.slug)
        is_solved = bool(submission and submission.is_correct)
        show_solution = is_solved or self.request.GET.get("solution") == "1"
        return self.render(
            "learning_studio/exercise.html",
            exercise=exercise,
            shown=exercises.shown(exercise, exercise.pk),
            solution=exercises.solution(exercise) if show_solution else "",
            is_solved=is_solved,
            given_text=submission.response.get("text", "") if submission else "",
            next_slug=slugs[position + 1] if position + 1 < len(slugs) else None,
        )
