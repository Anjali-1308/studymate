from dataclasses import dataclass

from django.http import Http404
from django.utils.translation import get_language

from .models import LearningActivity, TopicContent


@dataclass
class LessonStatus:
    lesson: TopicContent
    is_completed: bool


def lessons_for_topic(topic):
    """Published lessons for a learner's topic, each in the best available language."""
    if topic.catalog_topic_id is None:
        return []
    order = [get_language(), "en"]
    best = {}
    for lesson in TopicContent.objects.filter(topic_id=topic.catalog_topic_id, is_published=True):
        rank = order.index(lesson.language) if lesson.language in order else len(order)
        if lesson.slug not in best or rank < best[lesson.slug][0]:
            best[lesson.slug] = (rank, lesson)
    return sorted(
        (lesson for _, lesson in best.values()), key=lambda item: (item.sequence, item.slug)
    )


def lesson_statuses(user, topic):
    done = set(
        LearningActivity.objects.filter(
            user=user, topic=topic, completed_at__isnull=False
        ).values_list("lesson_slug", flat=True)
    )
    return [LessonStatus(lesson, lesson.slug in done) for lesson in lessons_for_topic(topic)]


def lesson_for_topic(topic, slug):
    """The lesson in the learner's language, or a 404 response."""
    for lesson in lessons_for_topic(topic):
        if lesson.slug == slug:
            return lesson
    raise Http404
