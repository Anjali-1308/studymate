"""Reads. Private data always takes the user."""

import datetime
import hashlib
import unicodedata

from django.utils import timezone

from goals.selectors import topics_for_goal
from syllabus.models import Category
from syllabus.selectors import FILLER, LEVEL_WORDS, search_templates, words

from .models import AiRequest, Course, CourseGoal, Question, TopicNote


def key_for(*texts):
    """The same key for the same words, whatever the capitals and spaces."""
    parts = [" ".join(unicodedata.normalize("NFKC", text).casefold().split()) for text in texts]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def saved_course(text, language):
    return Course.objects.filter(key=key_for(text), language=language).first()


def ready_template(text):
    """A published syllabus with this name, so "python" finds "Python for beginners"."""

    def meaning(value):
        return set(words(value)) - FILLER - LEVEL_WORDS

    wanted = meaning(text)
    for template in search_templates(text)[:3] if wanted else []:
        if wanted in (meaning(template.title), meaning(template.title_hi)):
            return template
    return None


def course_of(goal):
    """The AI course that the goal was made from, or None."""
    link = CourseGoal.objects.filter(goal=goal).select_related("course").first()
    return link.course if link else None


def course_title(goal):
    """The name that saved notes belong to. Renaming a goal does not lose them."""
    course = course_of(goal)
    if course:
        return course.title
    return goal.template.title if goal.template else goal.title


def is_exam(goal):
    course = course_of(goal)
    if course:
        return course.is_exam
    return bool(goal.template) and goal.template.category in (
        Category.GOVERNMENT,
        Category.ENTRANCE,
    )


def saved_note(topic, language, style=TopicNote.Style.NOTES):
    key = key_for(course_title(topic.goal), topic.title)
    return TopicNote.objects.filter(key=key, language=language, style=style).first()


def questions_for(user, topic):
    return Question.objects.filter(user=user, topic=topic)


def requests_today(user):
    since = timezone.now() - datetime.timedelta(days=1)
    return AiRequest.objects.filter(user=user, created_at__gte=since).count()


def neighbours(user, topic):
    """The position, the number of topics, and the topics before and after this one."""
    topics = list(topics_for_goal(user, topic.goal_id))
    index = topics.index(topic)
    return {
        "number": index + 1,
        "total": len(topics),
        "previous": topics[index - 1] if index else None,
        "next": topics[index + 1] if index + 1 < len(topics) else None,
    }
