"""Shows, reads and checks exercises. Answers are compared and never run as code."""

import random

from .exceptions import AnswerIncomplete
from .models import ExerciseSubmission, PracticeExercise
from .selectors import in_best_language

Kind = PracticeExercise.Kind
MAX_TEXT = 2000


def exercises_for(catalog_topic_ids):
    exercises = PracticeExercise.objects.filter(topic_id__in=catalog_topic_ids, is_published=True)
    by_topic = {}
    for exercise in exercises:
        by_topic.setdefault(exercise.topic_id, []).append(exercise)
    return {topic_id: in_best_language(items) for topic_id, items in by_topic.items()}


def exercises_for_topic(topic):
    found = exercises_for([topic.catalog_topic_id]).get(topic.catalog_topic_id, [])
    return sorted(found, key=lambda item: (len(item.slug), item.slug))


def solved_exercises(user):
    """Every exercise the learner solved at least once, in any language and goal."""
    return set(
        ExerciseSubmission.objects.filter(user=user, is_correct=True).values_list(
            "exercise__topic_id", "exercise__slug"
        )
    )


# --- Showing --------------------------------------------------------------------------


def _shuffled(items, seed):
    """Always the same order for a seed, and never the right one."""
    mixed = list(items)
    random.Random(seed).shuffle(mixed)
    if mixed == list(items):
        mixed = [*mixed[1:], mixed[0]]
    return mixed


def shown(exercise, seed):
    """What the learner sees, without anything that gives the answer away."""
    data = exercise.data
    if exercise.kind == Kind.MATCH:
        return {
            "left": [left for left, _right in data["pairs"]],
            "right": _shuffled([right for _left, right in data["pairs"]], seed),
        }
    if exercise.kind == Kind.ARRANGE:
        return {"lines": _shuffled(data["lines"], seed)}
    if exercise.kind == Kind.ERROR:
        return {"code_lines": exercise.code.splitlines()}
    return {}


# --- Reading --------------------------------------------------------------------------


def read_response(exercise, seed, *, text="", choices=(), line=None):
    """Turn the raw answer into what is saved. Raises an error when something is missing.

    choices, for "match": for every left side the index of the shown right side.
    choices, for "arrange": for every shown line its place, starting with 1.
    """
    view = shown(exercise, seed)
    if exercise.kind in (Kind.FILL, Kind.OUTPUT):
        text = text.strip()[:MAX_TEXT]
        if not text:
            raise AnswerIncomplete
        return {"text": text}
    if exercise.kind == Kind.ERROR:
        if line is None or not 1 <= line <= len(view["code_lines"]):
            raise AnswerIncomplete
        return {"line": line}
    if exercise.kind == Kind.MATCH:
        right = view["right"]
        if len(choices) != len(view["left"]) or not all(
            choice is not None and 0 <= choice < len(right) for choice in choices
        ):
            raise AnswerIncomplete
        return {"matches": [right[choice] for choice in choices]}
    lines = view["lines"]
    if any(choice is None for choice in choices) or sorted(choices) != list(
        range(1, len(lines) + 1)
    ):
        raise AnswerIncomplete
    places = dict(zip(choices, lines, strict=True))
    return {"lines": [places[place] for place in sorted(places)]}


# --- Checking -------------------------------------------------------------------------


def _same_quotes(text):
    for quote in "'“”‘’":
        text = text.replace(quote, '"')
    return text


def _output(text):
    """Extra spaces and empty lines do not matter, capital letters do."""
    lines = (" ".join(line.split()) for line in _same_quotes(text).splitlines())
    return [line for line in lines if line]


def _word(text, ignore_case):
    text = "".join(_same_quotes(text).split())
    return text.casefold() if ignore_case else text


def is_right(exercise, response):
    data = exercise.data
    if exercise.kind == Kind.FILL:
        ignore_case = data.get("ignore_case", False)
        given = _word(response["text"], ignore_case)
        return any(_word(answer, ignore_case) == given for answer in data["answers"])
    if exercise.kind == Kind.OUTPUT:
        return _output(response["text"]) == _output(data["output"])
    if exercise.kind == Kind.ERROR:
        return response["line"] == data["line"]
    if exercise.kind == Kind.MATCH:
        return response["matches"] == [right for _left, right in data["pairs"]]
    return response["lines"] == data["lines"]


def solution(exercise):
    """The right answer, ready to show: a text, or code."""
    data = exercise.data
    if exercise.kind == Kind.FILL:
        return exercise.code.replace("___", data["answers"][0])
    if exercise.kind == Kind.OUTPUT:
        return data["output"]
    if exercise.kind == Kind.ERROR:
        return data.get("fixed", "")
    if exercise.kind == Kind.MATCH:
        return "\n".join(f"{left}  →  {right}" for left, right in data["pairs"])
    return "\n".join(data["lines"])
