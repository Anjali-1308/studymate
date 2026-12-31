from goals.models import LearningTopic
from goals.topic_services import set_status

from .models import QuizAttempt
from .selectors import lesson_statuses


def complete_topic_if_done(user, topic):
    """Finish a topic when all its lessons are done and a quiz was passed.

    Topics without lessons or without a passed quiz are finished only by the learner.
    """
    lessons = lesson_statuses(user, topic)
    if not lessons or not all(item.is_completed for item in lessons):
        return False
    attempts = QuizAttempt.objects.filter(user=user, topic=topic, finished_at__isnull=False)
    if not any(attempt.is_passed for attempt in attempts):
        return False
    set_status(user, topic.goal_id, topic.pk, LearningTopic.Status.COMPLETED)
    return True
