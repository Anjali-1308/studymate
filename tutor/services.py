"""One name is enough: the course, the timetable and the notes follow from it."""

import datetime
import math

from django.conf import settings
from django.db import transaction
from django.utils.translation import get_language

from accounts.models import Language
from accounts.profile_services import get_availability, get_profile
from goals import topic_services
from goals.models import LearningGoal, LearningTopic
from goals.selectors import daily_load, goals_for_user
from goals.services import create_goal
from planner import services as planner
from planner.exceptions import PlannerError
from planner.models import StudySession
from planner.selectors import local_today, sessions_between

from . import ai, prompts, selectors
from .content import clean_course, clean_sections
from .exceptions import CannotTeach, DailyLimit, NotConnected, NothingAsked
from .models import AiRequest, Course, CourseGoal, Question, TopicNote

MAX_TEXT = 150
MAX_QUESTION = 1000
# Room for revision and for days on which nothing was done.
EXTRA_DAYS = 3
FIRST_REMINDER = datetime.time(9, 0)


def current_language():
    language = (get_language() or "en")[:2]
    return language if language in Language.values else Language.ENGLISH.value


# --- Course ---------------------------------------------------------------------------


def start_course(user, text):
    """Returns the goal and whether it is new. It has all topics and a timetable."""
    text = " ".join(text.split())[:MAX_TEXT]
    if not text:
        raise NothingAsked
    language = current_language()
    template = selectors.ready_template(text)
    course = None if template else _course(user, text, language)
    title = template.local_title if template else course.title
    same = goals_for_user(user).filter(title__iexact=title)
    existing = same.exclude(status=LearningGoal.Status.COMPLETED).first()
    if existing:
        return existing, False

    minutes = template.total_minutes if template else sum(item["minutes"] for item in course.topics)
    with transaction.atomic():
        goal = create_goal(
            user,
            _goal_data(user, title, template, course, minutes),
            template=template,
        )
        if course:
            CourseGoal.objects.create(goal=goal, course=course)
            topic_services.add_prepared(user, goal.pk, _topics(course))
        _turn_on_reminder(user)
    plan_again(user)
    return goal, True


def _course(user, text, language):
    course = selectors.saved_course(text, language)
    if course:
        return course
    data, model = _ask(user, prompts.course(text, language), clean_course)
    if data is None:
        raise CannotTeach
    course, _ = Course.objects.get_or_create(
        key=selectors.key_for(text), language=language, defaults={**data, "ai_model": model}
    )
    return course


def _topics(course):
    return [
        {
            "title": item["title"],
            "description": item["about"],
            "estimated_minutes": item["minutes"],
            "priority": item["importance"],
        }
        for item in course.topics
    ]


def _goal_data(user, title, template, course, minutes):
    today = local_today(user)
    load = daily_load(user)
    # What other courses leave of the learner's daily time, but never less than one session.
    daily = min(60, max(15, load.limit - load.planned))
    study_days = sum(slot.is_active for slot in get_availability(user)) or 7
    days = math.ceil(math.ceil(minutes / daily) * 7 / study_days) + EXTRA_DAYS
    return {
        "title": title,
        "description": course.summary if course else "",
        "subject": template.subject.local_title if template else course.title,
        "level": template.level if template else get_profile(user).level,
        "start_date": today,
        "target_date": today + datetime.timedelta(days=days),
        "daily_minutes": daily,
        "planning_mode": LearningGoal.PlanningMode.SUGGESTED,
    }


def _turn_on_reminder(user):
    """The first course comes with a daily reminder. The learner can change it in the profile."""
    profile = get_profile(user)
    if profile.reminder_time is None and goals_for_user(user).count() == 1:
        profile.reminder_time = FIRST_REMINDER
        profile.save(update_fields=["reminder_time", "updated_at"])


def plan_again(user):
    try:
        planner.generate_timetable(user)
    except PlannerError:
        # For example when every topic is finished.
        pass


# --- Notes ----------------------------------------------------------------------------


def make_note(user, topic, style=TopicNote.Style.NOTES):
    """The saved note, or a new one that from now on everybody gets."""
    language = current_language()
    note = selectors.saved_note(topic, language, style)
    if note:
        return note
    course = selectors.course_title(topic.goal)
    write = prompts.easy if style == TopicNote.Style.EASY else prompts.notes
    sections, model = _ask(user, write(course, topic.title, language), clean_sections)
    note, _ = TopicNote.objects.get_or_create(
        key=selectors.key_for(course, topic.title),
        language=language,
        style=style,
        defaults={
            "course_title": course,
            "topic_title": topic.title,
            "sections": sections,
            "ai_model": model,
        },
    )
    return note


def ask_question(user, topic, text):
    """Answers the learner's own question. Only this learner sees it."""
    text = text.strip()[:MAX_QUESTION]
    if not text:
        raise NothingAsked
    language = current_language()
    prompt = prompts.answer(selectors.course_title(topic.goal), topic.title, text, language)
    sections, _ = _ask(user, prompt, clean_sections)
    return Question.objects.create(
        user=user, topic=topic, text=text, language=language, sections=sections
    )


def finish_topic(user, topic):
    """Understood. Today's session of this topic is done, and the timetable moves up."""
    today = local_today(user)
    session = (
        sessions_between(user, today, today)
        .filter(topic=topic, status=StudySession.Status.PLANNED)
        .first()
    )
    if session:
        planner.set_done(user, session.pk, True)
    topic_services.set_status(user, topic.goal_id, topic.pk, LearningTopic.Status.COMPLETED)
    plan_again(user)


def _ask(user, prompt, clean):
    """Not inside a transaction, because an answer can take a minute."""
    if not ai.is_connected():
        raise NotConnected
    if selectors.requests_today(user) >= settings.AI_DAILY_LIMIT:
        raise DailyLimit
    AiRequest.objects.create(user=user)
    return ai.ask(prompt, clean)
