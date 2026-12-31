from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from gamification.services import Reason, award, topic_key
from goals.models import LearningTopic
from goals.topic_services import set_status
from progress.models import StudyActivityLog
from progress.services import record_activity
from syllabus.models import CatalogTopic

from .completion import complete_topic_if_done
from .exceptions import AnswersMissing
from .models import (
    ContentSection,
    Flashcard,
    LearningActivity,
    PracticeExercise,
    QuizOption,
    QuizQuestion,
    TopicContent,
)

AI_SOURCE = (
    "Written by AI (Claude) for StudyMate. The code examples were run and give the output shown. "
    "The text has not been reviewed by a person yet."
)


@dataclass
class Result:
    section: ContentSection
    chosen: int | None
    is_right: bool


@transaction.atomic
def submit_lesson(user, topic, lesson, answers):
    """Check the answers. The lesson is completed when all of them are right.

    answers maps a section id to the index of the chosen option. Only opening a lesson never
    completes it. Returns the results and whether the lesson is completed now.
    """
    User.objects.select_for_update().get(pk=user.pk)
    results = []
    for section in lesson.sections.all():
        if section.kind != ContentSection.Kind.CHECK:
            continue
        chosen = answers.get(section.pk)
        if chosen is None or not 0 <= chosen < len(section.options):
            raise AnswersMissing
        results.append(Result(section, chosen, chosen == section.answer))

    activity, _created = LearningActivity.objects.get_or_create(
        user=user, topic=topic, lesson_slug=lesson.slug
    )
    activity.attempts += 1
    passed = all(result.is_right for result in results)
    is_new = passed and activity.completed_at is None
    if is_new:
        activity.completed_at = timezone.now()
        record_activity(
            user,
            kind=StudyActivityLog.Kind.LESSON,
            event_key=f"lesson:{topic.pk}:{lesson.slug}",
            topic=topic,
        )
    activity.save()
    if topic.status == LearningTopic.Status.PENDING:
        set_status(user, topic.goal_id, topic.pk, LearningTopic.Status.IN_PROGRESS)
    if is_new:
        award(user, Reason.LESSON, topic_key(topic, lesson.slug))
        complete_topic_if_done(user, topic)
    return results, passed


@transaction.atomic
def load_lessons(lessons, *, publish=False):
    """Add missing starter lessons. Returns the number added and the unknown topics."""
    topics = _catalog_topics()
    added, unknown = 0, []
    for lesson in lessons:
        topic = topics.get(lesson["topic"])
        if topic is None:
            unknown.append(lesson["topic"])
            continue
        for language in ("en", "hi"):
            content, created = TopicContent.objects.get_or_create(
                topic=topic,
                slug="lesson-1",
                language=language,
                defaults={
                    "title": lesson["title"][language],
                    "level": topic.level,
                    "source": AI_SOURCE,
                    "is_published": publish,
                },
            )
            if created:
                added += 1
                ContentSection.objects.bulk_create(
                    _section(content, number, data, language)
                    for number, data in enumerate(lesson["sections"], start=1)
                )
    return added, unknown


def _catalog_topics():
    return {
        f"{topic.subject.slug}.{topic.slug}": topic
        for topic in CatalogTopic.objects.select_related("subject")
    }


@transaction.atomic
def load_practice(topics, *, publish=False):
    """Add missing quiz questions and flashcards. Returns how many of each were added."""
    catalog = _catalog_topics()
    questions = cards = 0
    for data in topics:
        topic = catalog.get(data["topic"])
        if topic is None:
            continue
        for language in ("en", "hi"):
            shared = {"source": AI_SOURCE, "is_published": publish}
            for number, item in enumerate(data["questions"], start=1):
                question, created = QuizQuestion.objects.get_or_create(
                    topic=topic,
                    slug=f"question-{number}",
                    language=language,
                    defaults={
                        "kind": item["kind"],
                        "level": item["level"],
                        "text": item["text"][language],
                        "code": item["code"],
                        "explanation": item["why"][language],
                        **shared,
                    },
                )
                if created:
                    questions += 1
                    QuizOption.objects.bulk_create(
                        QuizOption(
                            question=question,
                            text=option[language],
                            is_correct=place == item["answer"],
                            sequence=place + 1,
                        )
                        for place, option in enumerate(item["options"])
                    )
            for number, item in enumerate(data["cards"], start=1):
                _card, created = Flashcard.objects.get_or_create(
                    topic=topic,
                    slug=f"card-{number}",
                    language=language,
                    defaults={
                        "front": item["front"][language],
                        "back": item["back"][language],
                        "sequence": number,
                        **shared,
                    },
                )
                cards += created
    return questions, cards


@transaction.atomic
def load_exercises(topics, *, publish=False):
    """Add missing exercises for games and practice. Returns how many were added."""
    catalog = _catalog_topics()
    added = 0
    for data in topics:
        topic = catalog.get(data["topic"])
        if topic is None:
            continue
        for language in ("en", "hi"):
            for number, item in enumerate(data["exercises"], start=1):
                _exercise, created = PracticeExercise.objects.get_or_create(
                    topic=topic,
                    slug=f"exercise-{number}",
                    language=language,
                    defaults={
                        "kind": item["kind"],
                        "level": item["level"],
                        "text": item["text"][language],
                        "code": item["code"],
                        "data": _exercise_data(topic, item, language),
                        "hint": item["hint"][language],
                        "explanation": item["why"][language],
                        "source": AI_SOURCE,
                        "is_published": publish,
                    },
                )
                added += created
    return added


def _exercise_data(topic, item, language):
    if item["kind"] == "fill":
        # SQL words may be written in small letters.
        return {"answers": item["answers"], "ignore_case": topic.subject.slug == "sql"}
    if item["kind"] == "match":
        return {"pairs": [[left[language], right[language]] for left, right in item["pairs"]]}
    if item["kind"] == "arrange":
        return {"lines": item["lines"]}
    if item["kind"] == "error":
        return {"line": item["line"], "fixed": item["fixed"]}
    return {"output": item["output"]}


def _section(content, number, data, language):
    return ContentSection(
        content=content,
        sequence=number,
        kind=data["kind"],
        title=data["title"][language],
        body=data["body"][language],
        code=data["code"],
        output=data["output"],
        options=[option[language] for option in data["options"]],
        answer=data["answer"],
        explanation=data["why"][language],
    )
