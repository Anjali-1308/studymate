"""Rules for the topics inside a goal. Every function checks that the goal is the user's own."""

from django.db import transaction
from django.utils import timezone

from accounts.models import User

from .exceptions import (
    CircularPrerequisite,
    DuplicateTopic,
    InvalidPrerequisite,
    TooManyTopics,
)
from .models import LearningGoal, LearningTopic, TopicPrerequisite
from .selectors import goal_for_user, topic_for_user
from .signals import topic_completed

MAX_TOPICS = 300
EDITABLE_FIELDS = ("title", "description", "estimated_minutes", "priority")


@transaction.atomic
def add_topic(user, goal_id, data):
    goal = _locked_goal(user, goal_id)
    _check_room(goal, 1)
    topic = LearningTopic(goal=goal, sequence=_next_sequence(goal), **_editable(data))
    _check_duplicate(topic)
    topic.save()
    _set_prerequisites(topic, data.get("prerequisites", []))
    return topic


@transaction.atomic
def add_many(user, goal_id, titles, *, estimated_minutes):
    """Add plain titles in order. Titles that the goal already has are skipped."""
    goal = _locked_goal(user, goal_id)
    known = _titles(goal)
    new = []
    for title in titles:
        title = " ".join(title.split())[:200]
        if title and title.casefold() not in known:
            known.add(title.casefold())
            new.append(title)
    _check_room(goal, len(new))
    first = _next_sequence(goal)
    LearningTopic.objects.bulk_create(
        LearningTopic(
            goal=goal, title=title, estimated_minutes=estimated_minutes, sequence=first + index
        )
        for index, title in enumerate(new)
    )
    return len(new)


@transaction.atomic
def add_prepared(user, goal_id, items):
    """Add complete topics to a new goal, in order."""
    goal = _locked_goal(user, goal_id)
    _check_room(goal, len(items))
    first = _next_sequence(goal)
    LearningTopic.objects.bulk_create(
        LearningTopic(goal=goal, sequence=first + index, **_editable(item))
        for index, item in enumerate(items)
    )


@transaction.atomic
def update_topic(user, goal_id, topic_id, data):
    _locked_goal(user, goal_id)
    topic = topic_for_user(user, goal_id, topic_id)
    for field, value in _editable(data).items():
        setattr(topic, field, value)
    _check_duplicate(topic)
    topic.save()
    if "prerequisites" in data:
        _set_prerequisites(topic, data["prerequisites"])
    return topic


@transaction.atomic
def delete_topic(user, goal_id, topic_id):
    _locked_goal(user, goal_id)
    topic_for_user(user, goal_id, topic_id).delete()


@transaction.atomic
def set_status(user, goal_id, topic_id, status):
    _locked_goal(user, goal_id)
    topic = topic_for_user(user, goal_id, topic_id)
    if topic.status != status:
        done = status == LearningTopic.Status.COMPLETED
        topic.status = status
        topic.completed_at = timezone.now() if done else None
        topic.save()
        if done:
            topic_completed.send(sender=LearningTopic, user=user, topic=topic)
    return topic


@transaction.atomic
def move_topic(user, goal_id, topic_id, direction):
    """Swap with the neighbour. At either end nothing happens."""
    goal = _locked_goal(user, goal_id)
    topic = topic_for_user(user, goal_id, topic_id)
    topics = list(goal.topics.all())
    position = topics.index(topic)
    target = position + (-1 if direction == "up" else 1)
    if 0 <= target < len(topics):
        topics[position], topics[target] = topics[target], topics[position]
    for sequence, item in enumerate(topics, start=1):
        if item.sequence != sequence:
            item.sequence = sequence
            item.save(update_fields=["sequence", "updated_at"])


@transaction.atomic
def apply_template(user, goal_id, template):
    """Copy a syllabus into the goal. Later edits never touch the shared syllabus."""
    goal = _locked_goal(user, goal_id)
    existing = {topic.title.casefold(): topic for topic in goal.topics.all()}
    items = list(template.items.select_related("topic").prefetch_related("prerequisites"))
    new_count = sum(item.topic.local_title.casefold() not in existing for item in items)
    _check_room(goal, new_count)

    sequence = _next_sequence(goal)
    copies, created = {}, set()
    for item in items:
        title = item.topic.local_title
        topic = existing.get(title.casefold())
        if topic is None:
            topic = LearningTopic.objects.create(
                goal=goal,
                catalog_topic=item.topic,
                title=title,
                estimated_minutes=item.minutes,
                priority=item.priority,
                sequence=sequence,
            )
            sequence += 1
            existing[title.casefold()] = topic
            created.add(item.pk)
        copies[item.pk] = topic

    # Only between new topics, so links the user made earlier cannot become a loop.
    TopicPrerequisite.objects.bulk_create(
        [
            TopicPrerequisite(topic=copies[item.pk], requires=copies[required.pk])
            for item in items
            for required in item.prerequisites.all()
            if item.pk in created and required.pk in created and item.pk != required.pk
        ],
        ignore_conflicts=True,
    )
    goal.template = template
    goal.planning_mode = LearningGoal.PlanningMode.SUGGESTED
    goal.save(update_fields=["template", "planning_mode", "updated_at"])
    return len(created)


def _locked_goal(user, goal_id):
    """One change at a time per user, in the same lock order as goals.services."""
    User.objects.select_for_update().get(pk=user.pk)
    return goal_for_user(user, goal_id)


def _editable(data):
    return {field: data[field] for field in EDITABLE_FIELDS if field in data}


def _titles(goal):
    return {title.casefold() for title in goal.topics.values_list("title", flat=True)}


def _next_sequence(goal):
    last = goal.topics.order_by("-sequence").first()
    return last.sequence + 1 if last else 1


def _check_room(goal, extra):
    if goal.topics.count() + extra > MAX_TOPICS:
        raise TooManyTopics


def _check_duplicate(topic):
    others = topic.goal.topics.exclude(pk=topic.pk)
    if topic.title.casefold() in {
        title.casefold() for title in others.values_list("title", flat=True)
    }:
        raise DuplicateTopic


def _set_prerequisites(topic, required):
    """Replace the topic's prerequisites. They must be in the same goal, without a loop."""
    wanted = {getattr(item, "pk", item) for item in required}
    own = set(topic.goal.topics.filter(pk__in=wanted).values_list("pk", flat=True))
    if own != wanted:
        raise InvalidPrerequisite

    links = {}
    for topic_id, requires_id in TopicPrerequisite.objects.filter(
        topic__goal=topic.goal
    ).values_list("topic_id", "requires_id"):
        links.setdefault(topic_id, set()).add(requires_id)
    queue, seen = list(wanted), set()
    while queue:
        current = queue.pop()
        if current == topic.pk:
            raise CircularPrerequisite
        if current not in seen:
            seen.add(current)
            queue.extend(links.get(current, ()))

    topic.prerequisite_links.all().delete()
    TopicPrerequisite.objects.bulk_create(
        TopicPrerequisite(topic=topic, requires_id=pk) for pk in sorted(wanted)
    )
