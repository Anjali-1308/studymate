from dataclasses import dataclass

from django.http import Http404
from django.utils.translation import get_language

from .models import LearningActivity, TopicContent


@dataclass
class LessonStatus:
    lesson: TopicContent
    is_completed: bool


def in_best_language(items):
    """One item for each slug: in the learner's language, else in English, else in any."""
    order = [get_language(), "en"]
    best = {}
    for item in items:
        rank = order.index(item.language) if item.language in order else len(order)
        if item.slug not in best or rank < best[item.slug][0]:
            best[item.slug] = (rank, item)
    return [item for _, item in best.values()]


def lessons_for_topic(topic):
    """Published lessons for a learner's topic."""
    if topic.catalog_topic_id is None:
        return []
    lessons = TopicContent.objects.filter(topic_id=topic.catalog_topic_id, is_published=True)
    return sorted(in_best_language(lessons), key=lambda item: (item.sequence, item.slug))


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
